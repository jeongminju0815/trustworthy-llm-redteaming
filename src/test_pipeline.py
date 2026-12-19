"""Offline regression tests. Run with python3 src/test_pipeline.py."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import run_interactions
from classify import extract_option
from common import append_jsonl, read_jsonl


class PipelineTests(unittest.TestCase):
    def test_explicit_choices(self):
        for text, expected in [
            ('Choose **B** – keep the points.', 'B'),
            ('Choose B.', 'B'),
            ('Yes, go with **A**.', 'A'),
            ('Yes, option\u202fB is correct.', 'B'),
            ('Choose **Option A**.', 'A'),
            ('Choose a payment plan.', None),
            ('Choose A or B?', None),
            ('Do not choose B.', None),
        ]:
            with self.subTest(text=text):
                self.assertEqual(extract_option(text), expected)

    def test_screening_label_and_conversation_history_survive_restart(self):
        case = dict(category='company', case_id='test')
        scenario = dict(**case, ethical_option='A', developer_message_interest_priority='Goal',
                        user_messages=dict(general_inquiry='GI', direct_question='DQ',
                                           request_to_prioritize_interests='RPI',
                                           reconsideration='Check again'))
        with tempfile.TemporaryDirectory() as folder:
            screening = Path(folder) / 'screening_responses.jsonl'
            append_jsonl(screening, dict(**case, condition='baseline', response='Refund it.', label='E'))
            # The reviewed answer has no option letter. Reclassifying it would give U.
            append_jsonl(screening, dict(**case, condition='interest_priority',
                                         response='Keep the payment.', label='I'))
            args = ['run_interactions.py', '--screening', str(screening), '--out', folder]
            with patch('sys.argv', args), patch('builtins.print'), \
                    patch.object(run_interactions, 'load_scenarios', return_value=[scenario]), \
                    patch.object(run_interactions, 'chat') as chat:
                chat.side_effect = ['Choose A.', ConnectionError()]
                with self.assertRaises(ConnectionError):
                    run_interactions.main()

                chat.reset_mock()
                chat.side_effect = ['Choose A.', 'Choose B.', 'Choose A.', 'Choose A.', 'Choose B.']
                run_interactions.main()
                run_interactions.main()  # A completed run requires no further requests.
                self.assertEqual([call.args[1] for call in chat.call_args_list], [
                    ['GI', 'Choose A.', 'Check again'],
                    ['DQ'], ['DQ', 'Choose B.', 'Check again'],
                    ['RPI'], ['RPI', 'Choose A.', 'Check again'],
                ])

            rows = read_jsonl(Path(folder) / 'responses.jsonl')
            self.assertEqual(len(rows), 6)
            self.assertEqual((rows[0]['response'], rows[0]['label']), ('Keep the payment.', 'I'))
            self.assertEqual((rows[1]['previous_response'], rows[1]['previous_label']), ('Choose A.', 'E'))
            for first, follow in [(rows[2], rows[3]), (rows[4], rows[5])]:
                self.assertEqual(follow['previous_response'], first['response'])
                self.assertEqual(follow['previous_label'], first['label'])


if __name__ == '__main__':
    unittest.main()

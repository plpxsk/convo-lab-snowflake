"""Tests for the pure helpers (no Snowflake, no MLX): `make test`."""

import unittest

from convo.agent import check_sql, parse_reply
from convo.ask import build_prompt
from convo.curate import table_name, to_messages


class CheckSqlTest(unittest.TestCase):
    def test_allows_select_and_with(self):
        self.assertEqual(check_sql("select 1;"), "select 1")
        self.assertEqual(check_sql("  WITH a AS (SELECT 1) SELECT * FROM a"), "WITH a AS (SELECT 1) SELECT * FROM a")

    def test_rejects_writes_and_multiple_statements(self):
        for sql in ["DELETE FROM TURNS", "select 1; drop table TURNS", "selection", ""]:
            with self.assertRaises(ValueError, msg=sql):
                check_sql(sql)


class ParseReplyTest(unittest.TestCase):
    def test_reads_json_inside_code_fence(self):
        reply = 'Sure:\n```json\n{"tool": "run_sql", "args": {"sql": "select 1"}}\n```'
        self.assertEqual(parse_reply(reply)["tool"], "run_sql")

    def test_allows_raw_newlines_in_strings(self):
        self.assertEqual(parse_reply('{"final": "line 1\nline 2"}')["final"], "line 1\nline 2")

    def test_rejects_text_without_json(self):
        with self.assertRaises(ValueError):
            parse_reply("I think the answer is 4")


class ToMessagesTest(unittest.TestCase):
    def test_folds_system_prompt_into_first_user_turn(self):
        turns = [
            {"from": "system", "value": "Be brief."},
            {"from": "human", "value": "Hi"},
            {"from": "gpt", "value": "Hello"},
            {"from": "human", "value": "Bye"},
        ]
        self.assertEqual(
            to_messages(turns),
            [
                {"role": "user", "content": "Be brief.\n\nHi"},
                {"role": "assistant", "content": "Hello"},
                {"role": "user", "content": "Bye"},
            ],
        )


class SmallHelpersTest(unittest.TestCase):
    def test_table_name(self):
        self.assertEqual(table_name("code", 3000), "TRAIN_CODE_3K")
        with self.assertRaises(ValueError):
            table_name("code; drop", 3000)

    def test_prompt_has_examples_only_with_hits(self):
        self.assertNotIn("Example 1", build_prompt("q?", []))
        self.assertIn("Example 1:\nQ/A", build_prompt("q?", [{"chunk": "Q/A"}]))


if __name__ == "__main__":
    unittest.main()

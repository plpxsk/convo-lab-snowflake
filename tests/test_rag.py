"""Regression checks for segmentation, retrieval defaults, and CLI reporting."""

import json
import unittest
import io
from pathlib import Path
from unittest.mock import Mock, patch

import typer
from rich.console import Console

from convo.agent import search_examples
from convo.chunk import split_answer
from convo.cli import print_hits, print_judged, resolve_run_id
from scripts.run_sql import read_sql


class SegmentsTest(unittest.TestCase):
    def test_preserves_text_and_limits_segments(self):
        for text in ['', 'short', 'word ' * 1000, 'x' * 2500,
                     'before\n```python\nunclosed',
                     'intro\n\n```python\n' + 'print(1)\n' * 200 + '```\n\nafter']:
            with self.subTest(text=text[:30]):
                parts = split_answer(text)
                self.assertTrue(all(0 < len(part) <= 1200 for part in parts))
                self.assertEqual(''.join(text.split()), ''.join(''.join(parts).split()))

    def test_keeps_fitting_code_block_together(self):
        code = '```python\n' + 'print(1)\n' * 80 + '```'
        self.assertTrue(any(code in part for part in split_answer('intro\n\n' + code)))

    def test_sql_embeds_the_same_source(self):
        sql = read_sql(Path('sql/07_search_service.sql'))
        deployed = sql.split('AS $$\n')[1].split('$$;')[0]
        scope = {}
        exec(deployed, scope)
        text = 'paragraph\n\n' + 'word ' * 1000
        self.assertEqual(scope['split_answer'](text), split_answer(text))
        self.assertIn(Path('convo/chunk.py').read_text(), deployed)


class RagCliTest(unittest.TestCase):
    def test_agent_delegates_to_configured_search_default(self):
        with patch('convo.agent.search', return_value=[]) as search:
            self.assertEqual(json.loads(search_examples(Mock(), 'q')), [])
            search.assert_called_once_with(unittest.mock.ANY, 'q', task_type=None)

    def test_segment_ids_and_named_retry_are_visible(self):
        console = Console(record=True, width=180, file=io.StringIO())
        with patch('convo.cli.console', console):
            print_hits([dict(pair_id='pair-1', segment_idx=2, task_type='code', language='python', chunk='example')])
            print_judged((0, 1), 'older-run')
        output = console.export_text()
        self.assertIn('pair-1', output)
        self.assertIn('--run-id older-run', output)

    def test_empty_run_is_rejected(self):
        with patch('convo.eval.latest_run_id', return_value=None):
            with self.assertRaises(typer.BadParameter):
                resolve_run_id(Mock(), None)
        with patch('convo.eval.existing_variants', return_value=set()):
            with self.assertRaises(typer.BadParameter):
                resolve_run_id(Mock(), 'missing')

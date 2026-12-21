"""模块化编排的稳定输入、输出和失败边界。"""

import unittest
from unittest.mock import patch

from tutorials.ingestion.examples.lesson_12 import build_record, transform
from tutorials.ingestion.exercises.lesson_12 import check_exercise
from tutorials.ingestion.solutions.lesson_12 import prepare_release


class PipelineTests(unittest.TestCase):
    def test_transform_preserves_extra_fields_and_input(self):
        original = {"title": "规程", "text": " 正文 ", "source_file": "接收.txt"}
        self.assertEqual(transform(original), {"title": "规程", "text": "正文", "source_file": "接收.txt"})
        self.assertEqual(original["text"], " 正文 ")

    def test_validation_stage_receives_cleaned_result(self):
        expected = {"title": "合成规程", "text": "正文"}
        with patch("tutorials.ingestion.examples.lesson_12.validate_record", return_value=expected) as validate:
            self.assertEqual(build_record("合成规程", " 正文 "), expected)
        validate.assert_called_once_with(expected)

    def test_empty_record_stops_conversion(self):
        with self.assertRaisesRegex(ValueError, "正文为空"):
            build_record("空白.txt", " \n ")

    def test_solution_passes_learner_checks(self):
        check_exercise(prepare_release)


if __name__ == "__main__":
    unittest.main()

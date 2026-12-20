import json
import unittest
from types import SimpleNamespace

from lib_regional_boxes.reforge import escape_layout, prepare_layouts, restore_templates


class TestLayouts(unittest.TestCase):
    def setUp(self):
        self.layout = json.dumps({"summary": {"caption": 'a "red" {mug|plate}'}, "items": [{"bbox": [0, 0, 1, 2]}]})
        self.prompt = self.layout + " {day|night} <lora:example:1>"

    def test_only_structural_delimiters_are_escaped(self):
        result = escape_layout(self.prompt)
        self.assertIn(r'\{"summary": \{', result)
        self.assertIn('{mug|plate}', result)
        self.assertTrue(result.endswith(" {day|night} <lora:example:1>"))
        self.assertEqual(escape_layout(result), result)
        for text in ('{red|blue}', '{"other": []}', 'plain', None, '{bad syntax'):
            self.assertEqual(escape_layout(text), text)

    def test_enabled_parser_only(self):
        dp = type('Script', (), {'__module__': 'sd_dynamic_prompts.dynamic_prompting', 'args_from': 1, 'args_to': 15})()
        for enabled, jinja, delimiter in ((True, False, "{"), (False, False, "{"), (True, True, "{"), (True, False, "[")):
            p = SimpleNamespace(prompt=[self.prompt, 'plain'], hr_prompt=self.layout, enable_hr=True,
                                scripts=SimpleNamespace(alwayson_scripts=[dp]),
                                script_args=[None, enabled] + [False] * 12 + [jinja])
            prepare_layouts(p, SimpleNamespace(dp_parser_variant_start=delimiter))
            expect = enabled and not jinja and delimiter == "{"
            self.assertEqual(p.prompt, [escape_layout(self.prompt) if expect else self.prompt, "plain"])
            self.assertEqual(p.hr_prompt, escape_layout(self.layout) if expect else self.layout)

    def test_inactive_hr_and_grid_template(self):
        dp = type("Script", (), {"__module__": "sd_dynamic_prompts.dynamic_prompting", "args_from": 0, "args_to": 1})()
        p = SimpleNamespace(prompt=self.prompt, hr_prompt=self.layout, enable_hr=False,
                            scripts=SimpleNamespace(alwayson_scripts=[dp]), script_args=[True])
        prepare_layouts(p, SimpleNamespace())
        self.assertEqual(p.hr_prompt, self.layout)
        self.assertNotEqual(p.prompt, self.prompt)
        p.main_prompt = p.prompt
        p.prompt_for_display = p.prompt
        p.extra_generation_params = {"Template": p.prompt}
        p.all_prompts = ["expanded"]
        restore_templates(p)
        self.assertEqual(p.main_prompt, self.prompt)
        self.assertEqual(p.prompt_for_display, self.prompt)
        self.assertEqual(p.extra_generation_params["Template"], self.prompt)
        self.assertEqual(p.all_prompts, ["expanded"])

    def test_literal_slashes_and_choices(self):
        try:
            from dynamicprompts.generators import CombinatorialPromptGenerator, RandomPromptGenerator
        except ImportError:
            self.skipTest("Dynamic Prompts is optional")
        for caption in (r"C:\Users\demo\image", r"C:\foo\bar", r"\{keep\}", 'a "quote"\n'):
            layout = json.dumps({"summary": {"caption": caption + " {red|blue}"}, "items": []})
            for gen in (CombinatorialPromptGenerator(), RandomPromptGenerator(seed=1)):
                outputs = gen.generate(escape_layout(layout), 2)
                self.assertTrue(outputs)
                for text in outputs:
                    self.assertIn(json.loads(text)["summary"]["caption"], [caption + " red", caption + " blue"])

        for count in range(1, 5):
            prefix = r"C:\folder" + "\\" * count
            value = prefix + "{red|blue}"
            layout = json.dumps({"summary": {"caption": value}, "items": []})
            outputs = CombinatorialPromptGenerator().generate(escape_layout(layout), 2)
            result = [json.loads(text)["summary"]["caption"] for text in outputs]
            expected = [value] if count % 2 else [prefix + "red", prefix + "blue"]
            self.assertCountEqual(result, expected)

"""Protect the object delimiters in Regional Boxes prompts from Dynamic Prompts."""

import json
import re


# Skip quoted strings so {red|blue} and wildcards in captions still work.
_OBJECT_TOKENS = re.compile(r'"(?:\\.|[^"\\])*"|[{}]')


def escape_layout(prompt):
    if not isinstance(prompt, str) or not prompt.lstrip().startswith("{"):
        return prompt
    start = len(prompt) - len(prompt.lstrip())
    try:
        layout, end = json.JSONDecoder().raw_decode(prompt, start)
    except (ValueError, RecursionError):
        return prompt
    if not isinstance(layout, dict) or not (
        (isinstance(layout.get("summary"), dict) and isinstance(layout.get("items"), list))
        or isinstance(layout.get("layers"), list)
        or isinstance(layout.get("compositional_deconstruction"), dict)
        or ("subjects_lifecycle" in layout and "events" in layout)
    ):
        return prompt

    def escape_slashes(match):
        run, brace = match.groups()
        # Two JSON slashes represent one literal slash. An odd number of
        # literal slashes protects the brace, an even number leaves a choice.
        escape = "\\" if brace and (len(run) // 2) % 2 else ""
        return run * 2 + escape + brace

    def protect(match):
        token = match[0]
        if len(token) == 1:
            return "\\" + token
        return re.sub(r"(\\+)([{}]?)", escape_slashes, token)

    protected = _OBJECT_TOKENS.sub(protect, prompt[:end])
    return protected + prompt[end:]


def prepare_layouts(p, opts):
    """Escape once, before setup_prompts, only for the standard variant parser."""
    if getattr(p, "_ad_restore_call", False):
        return
    if (getattr(opts, "dp_parser_variant_start", "{"), getattr(opts, "dp_parser_variant_end", "}")) != ("{", "}"):
        return
    for script in getattr(getattr(p, "scripts", None), "alwayson_scripts", ()):
        if not type(script).__module__.startswith("sd_dynamic_prompts."):
            continue
        args = p.script_args[script.args_from:script.args_to]
        # reForge's Dynamic Prompts script takes enabled first and Jinja at index 13.
        if not args or not args[0] or (len(args) > 13 and args[13]):
            return
        originals = {}

        def prepare(text):
            result = escape_layout(text)
            if result != text:
                originals[result] = text
            return result

        keys = ("prompt", "hr_prompt") if getattr(p, "enable_hr", False) else ("prompt",)
        for key in keys:
            value = getattr(p, key, None)
            if value:
                setattr(p, key, [prepare(s) for s in value] if isinstance(value, list) else prepare(value))
        if originals:
            p._regional_boxes_templates = originals
        return


def restore_templates(p):
    """DP keeps the raw template for a grid. Restore only the exact escaped inputs."""
    originals = getattr(p, "_regional_boxes_templates", None)
    if not originals:
        return
    for key in ("prompt", "hr_prompt", "main_prompt", "hr_main_prompt", "prompt_for_display"):
        value = getattr(p, key, None)
        if isinstance(value, list):
            setattr(p, key, [originals.get(v, v) if isinstance(v, str) else v for v in value])
        elif isinstance(value, str) and value in originals:
            setattr(p, key, originals[value])
    params = getattr(p, "extra_generation_params", None) or {}
    if isinstance(params.get("Template"), str) and params["Template"] in originals:
        params["Template"] = originals[params["Template"]]
    del p._regional_boxes_templates

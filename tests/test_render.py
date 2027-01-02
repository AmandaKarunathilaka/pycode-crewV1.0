from pycode.cli.render import describe_call, summarize


def test_describe_call_shows_main_argument():
    assert describe_call("write_file", '{"path": "calc.py", "content": "x = 1"}') == "Write(calc.py)"


def test_describe_call_without_main_argument():
    assert describe_call("run_tests", '{"target": ""}') == "Test"


def test_describe_call_bad_json():
    assert describe_call("read_file", "not json") == "Read"


def test_summarize_run_output():
    out = "$ python -m pytest -q\nexit code 0\n........\n8 passed in 0.04s"
    assert summarize(out) == "exit code 0 · 8 passed in 0.04s"


def test_summarize_multiline_text():
    assert summarize("line one\nline two\nline three") == "line one  (+2 lines)"
import io
import os
import pathlib
from collections.abc import Generator

import pytest
from asserts import assert_equal
from rangef import core as rangef


@pytest.mark.parametrize(
    ('lines', 'before', 'after'),
    [
        ([], 0, 0),
        ([''], 1, 0),
        ([' ', '', 'foo'], 2, 0),
        (['foo', ''], 0, 1),
        ([' ', '', 'foo', '  ', 'bar', 'baz', '', '', ''], 2, 3),
        ([' ', '', 'foo', '  ', 'bar', 'baz', '', '', 'quux'], 2, 0),
    ],
)
def test_count_surrounding_blank_lines(lines: list[str], before: int, after: int) -> None:
    """Verify blank lines are counted correctly before and after content.
    """
    actual = rangef.count_surrounding_blank_lines(lines)
    assert_equal((before, after), actual)


@pytest.mark.parametrize(
    ('input', 'expected'),
    [
        ('foo\n', 'foo\n'),
        ('    foo\n', '    foo\n'),
        ('    if True:\n', '    if True:\n'),
        ('\n\n        x=3\n\n', '\n\n        x = 3\n\n'),
        ('elif x==5:\n', 'elif x == 5:\n'),
        ("'''\n'''\n", "'''\n'''\n"),
        ('    finally :\n', '    finally:\n'),
        ('    def f():\n        pass\n', '    def f():\n        pass\n'),
        ('    def f(a,\n          b):\n', '    def f(a, b):\n'),
    ],
)
def test_rangef(input: str, expected: str) -> None:
    """Verify rangef formats Python code correctly with yapf.
    """
    in_fp = io.StringIO(input)
    out_fp = io.StringIO()
    exit_code = rangef.rangef(in_fp, out_fp, args=['--style=pep8', '--no-local-style'])
    assert_equal(exit_code, 0)
    output = out_fp.getvalue()
    assert_equal(output, expected)


class TestConfig:
    @pytest.fixture
    def working_dir(
        self, tmp_path: pathlib.Path
    ) -> Generator[pathlib.Path, None, None]:
        """Provide a temporary, current working directory.
        """
        orig_cwd = pathlib.Path.cwd()

        working_dir = tmp_path / 'project' / 'component'
        working_dir.mkdir(parents=True)
        os.chdir(working_dir)
        yield working_dir

        os.chdir(orig_cwd)

    def test_detection(self, working_dir: pathlib.Path) -> None:
        """Verify yapf configuration files are detected and applied.
        """
        orig = "['abcdefghijklm', 'nopqrstuvwxyz']\n"

        def do_format() -> str:
            in_fp = io.StringIO(orig)
            out_fp = io.StringIO()
            assert_equal(rangef.rangef(in_fp, out_fp), 0)
            return out_fp.getvalue()

        assert_equal(do_format(), orig)

        with (working_dir.parent / 'pyproject.toml').open('w') as fp:
            fp.write("""
[tool.yapf]
based_on_style = "pep8"
column_limit = 25
            """)

        expected = "[\n    'abcdefghijklm',\n    'nopqrstuvwxyz'\n]\n"
        result = do_format()
        assert_equal(result, expected)

        (working_dir / '.git').mkdir()
        assert_equal(do_format(), orig)


def test_rangef_with_style_argument() -> None:
    """Verify rangef respects yapf style arguments passed from command line.
    """
    code = "x=1+2\n"
    expected = "x = 1 + 2\n"

    in_fp = io.StringIO(code)
    out_fp = io.StringIO()
    exit_code = rangef.rangef(in_fp, out_fp, args=['--style=pep8'])
    assert_equal(exit_code, 0)
    assert_equal(out_fp.getvalue(), expected)


def test_rangef_with_column_limit() -> None:
    """Verify rangef applies yapf column limit from style arguments.
    """
    code = "result = some_function(arg1, arg2, arg3, arg4, arg5)\n"

    in_fp = io.StringIO(code)
    out_fp = io.StringIO()
    exit_code = rangef.rangef(
        in_fp,
        out_fp,
        args=['--style={based_on_style: pep8, column_limit: 40}']
    )
    assert_equal(exit_code, 0)
    output = out_fp.getvalue()
    assert 'some_function(' in output
    assert len(output.split('\n')[0]) <= 40


def test_rangef_indented_block_with_args() -> None:
    """Verify rangef formats indented code blocks with yapf arguments.
    """
    code = "    def foo(x,y):\n        return x+y\n"
    expected = "    def foo(x, y):\n        return x + y\n"

    in_fp = io.StringIO(code)
    out_fp = io.StringIO()
    exit_code = rangef.rangef(in_fp, out_fp, args=['--style=pep8'])
    assert_equal(exit_code, 0)
    assert_equal(out_fp.getvalue(), expected)


def test_rangef_preserves_blank_lines_with_args() -> None:
    """Verify rangef preserves surrounding blank lines when using arguments.
    """
    code = "\n\n    x=1\n\n"
    expected = "\n\n    x = 1\n\n"

    in_fp = io.StringIO(code)
    out_fp = io.StringIO()
    exit_code = rangef.rangef(in_fp, out_fp, args=['--style=pep8'])
    assert_equal(exit_code, 0)
    assert_equal(out_fp.getvalue(), expected)


def test_rangef_class_method() -> None:
    """Verify rangef formats method inside class with proper indentation.
    """
    code = "    def method(self,x,y):\n        return x+y\n"
    expected = "    def method(self, x, y):\n        return x + y\n"

    in_fp = io.StringIO(code)
    out_fp = io.StringIO()
    exit_code = rangef.rangef(in_fp, out_fp, args=['--style=pep8'])
    assert_equal(exit_code, 0)
    assert_equal(out_fp.getvalue(), expected)


def test_rangef_multiple_style_options() -> None:
    """Verify rangef handles multiple yapf style configuration options.
    """
    code = "x=1\n"
    expected = "x = 1\n"

    in_fp = io.StringIO(code)
    out_fp = io.StringIO()
    exit_code = rangef.rangef(
        in_fp,
        out_fp,
        args=[
            '--style={based_on_style: pep8, spaces_before_comment: 2, '
            'split_before_logical_operator: true}'
        ]
    )
    assert_equal(exit_code, 0)
    assert_equal(out_fp.getvalue(), expected)


def test_vim_ale_use_case() -> None:
    """Verify rangef works as Vim/ALE would use it for range formatting.

    Simulates selecting a method inside a class and formatting just that
    method, which is the primary use case with Vim's visual selection.
    """
    selected_lines = (
        "    def calculate_total(self,items,tax_rate):\n"
        "        subtotal=sum(item.price for item in items)\n"
        "        tax=subtotal*tax_rate\n"
        "        return subtotal+tax\n"
    )

    expected = (
        "    def calculate_total(self, items, tax_rate):\n"
        "        subtotal = sum(item.price for item in items)\n"
        "        tax = subtotal * tax_rate\n"
        "        return subtotal + tax\n"
    )

    in_fp = io.StringIO(selected_lines)
    out_fp = io.StringIO()
    exit_code = rangef.rangef(in_fp, out_fp, args=['--style=pep8'])
    assert_equal(exit_code, 0)
    assert_equal(out_fp.getvalue(), expected)


if __name__ == '__main__':
    pytest.main([__file__])

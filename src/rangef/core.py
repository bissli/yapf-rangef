import itertools
import pathlib
import sys
import tempfile
import tokenize
from collections.abc import Iterable
from typing import IO, NamedTuple

from yapf.yapflib import yapf_api

__version__ = '1.0.0'

SINGLE_INDENT = ' ' * 4


class WrapInfo(NamedTuple):
    """Describes the changes made when wrapping text."""

    n_blank_before: int = 0
    n_blank_after: int = 0
    n_fake_before: int = 0
    trailing_fake_pass: bool = False


def _indent_levels(line: str) -> int:
    """Determine how many indent levels a line has.
    """
    spaces = len(line) - len(line.lstrip())
    levels, remainder = divmod(spaces, 4)
    if remainder:
        raise ValueError('indent of first line must be a multiple of four')
    return levels


def _fake_before_lines(first_line: str) -> list[str]:
    """Construct the fake lines that should go before the text."""

    fake_lines = []
    indent_levels = _indent_levels(first_line)

    for i in range(indent_levels):
        prefix = SINGLE_INDENT * i
        fake_lines.append(f'{prefix}if True:\n')

    try:
        first_token: tokenize.TokenInfo | None = next(tokenize.generate_tokens(iter([first_line.lstrip()]).__next__))
    except tokenize.TokenError:
        first_token = None
    if first_token and first_token.type == tokenize.NAME:
        name = first_token.string
        prefix = SINGLE_INDENT * indent_levels
        if name in {'else', 'elif'}:
            fake_lines.extend((f'{prefix}if True:\n', f'{prefix}{SINGLE_INDENT}pass\n'))
        elif name in {'except', 'finally'}:
            fake_lines.extend((f'{prefix}try:\n', f'{prefix}{SINGLE_INDENT}pass\n'))

    return fake_lines


def wrap_lines(lines: list[str]) -> tuple[list[str], WrapInfo]:
    """Wrap input lines with fake text to create a complete source document.
    """
    n_blank_before, n_blank_after = count_surrounding_blank_lines(lines)
    until = len(lines) - n_blank_after
    lines = lines[n_blank_before:until]
    if not lines:
        wrap_info = WrapInfo(n_blank_before=n_blank_before, n_blank_after=n_blank_after)
        return lines, wrap_info
    fake_before_lines = _fake_before_lines(lines[0])
    last_line = lines[-1].rstrip()
    if last_line.endswith(':'):
        lines[-1] = last_line + ' pass\n'
        trailing_fake_pass = True
    else:
        trailing_fake_pass = False

    lines = fake_before_lines + lines
    wrap_info = WrapInfo(
        n_blank_before=n_blank_before,
        n_blank_after=n_blank_after,
        n_fake_before=len(fake_before_lines),
        trailing_fake_pass=trailing_fake_pass,
    )
    return lines, wrap_info


def _find_yapf_config(start_path: pathlib.Path) -> str | None:
    """Search for yapf config file in directory hierarchy.

    Searches upward from start_path for .style.yapf, setup.cfg, or pyproject.toml
    files, stopping at a .git directory or filesystem root.
    """
    config_filenames = ['.style.yapf', 'setup.cfg', 'pyproject.toml']

    current = start_path if start_path.is_dir() else start_path.parent

    while current != current.parent:
        if (current / '.git').exists():
            break

        for config_file in config_filenames:
            config_path = current / config_file
            if config_path.exists():
                return str(config_path)

        current = current.parent

    return None


def format_lines(lines: list[str], yapf_args: list[str] | None = None) -> list[str] | None:
    """Format lines using yapf with the specified arguments.
    """
    if yapf_args is None:
        yapf_args = []

    yapf_args = yapf_args.copy()

    with tempfile.NamedTemporaryFile(suffix='.py', dir=pathlib.Path.cwd(), mode='wt', delete=False) as fp:
        temp_name = fp.name
        fp.writelines(lines)

    try:
        if '--quiet' in yapf_args:
            yapf_args.remove('--quiet')
        if '--in-place' in yapf_args:
            yapf_args.remove('--in-place')

        style_config = None
        no_local_style = False

        i = 0
        while i < len(yapf_args):
            arg = yapf_args[i]
            if arg.startswith('--style='):
                style_config = arg.split('=', 1)[1]
                yapf_args.pop(i)
            elif arg == '--style' and i + 1 < len(yapf_args):
                style_config = yapf_args[i + 1]
                yapf_args.pop(i)
                yapf_args.pop(i)
            elif arg == '--no-local-style':
                no_local_style = True
                yapf_args.pop(i)
            else:
                i += 1

        if no_local_style:
            if style_config is None:
                style_config = 'pep8'
        else:
            if style_config is None:
                discovered_config = _find_yapf_config(pathlib.Path(temp_name))
                style_config = discovered_config or 'pep8'

        reformatted_code, encoding, changed = yapf_api.FormatFile(
            temp_name,
            style_config=style_config
        )

        if reformatted_code is None:
            return None

        return reformatted_code.splitlines(keepends=True)
    finally:
        pathlib.Path(temp_name).unlink(missing_ok=True)


def unwrap_lines(lines: list[str], wrap_info: WrapInfo) -> list[str]:
    """Unwrap previously-wrapped text."""

    lines = lines[wrap_info.n_fake_before:]

    if wrap_info.trailing_fake_pass and lines:
        if lines[-1].strip() == 'pass':
            lines = lines[:-1]
        else:
            last_line = lines[-1].rstrip()
            if last_line.endswith(' pass'):
                lines[-1] = last_line[:-5] + '\n'

    fmt_n_blank_before, _ = count_surrounding_blank_lines(lines)
    lines = lines[fmt_n_blank_before:]

    blank_before = ['\n'] * wrap_info.n_blank_before
    blank_after = ['\n'] * wrap_info.n_blank_after

    return blank_before + lines + blank_after


def rangef(in_fp: IO[str], out_fp: IO[str], args: list[str] | None = None) -> int:
    """Format partial Python code from input stream to output stream.
    """
    try:
        lines = in_fp.readlines()
    except Exception as e:
        sys.stderr.write(f"Error reading input: {e}\n")
        return 1

    lines, wrap_info = wrap_lines(lines)

    try:
        formatted_lines = format_lines(lines, yapf_args=args)
    except Exception as e:
        sys.stderr.write(f"Error formatting code: {e}\n")
        return 1

    if formatted_lines is None:
        sys.stderr.write("Error: yapf formatting failed\n")
        return 1

    lines = unwrap_lines(formatted_lines, wrap_info)

    try:
        for line in lines:
            out_fp.write(line)
    except Exception as e:
        sys.stderr.write(f"Error writing output: {e}\n")
        return 1

    return 0


def count_surrounding_blank_lines(lines: Iterable[str]) -> tuple[int, int]:
    """Count blank lines before and after content in an iterable.
    """
    before, after = 0, 0
    grouper = itertools.groupby(lines, lambda s: s.isspace() or not s)
    try:
        is_blank, group = next(grouper)
    except StopIteration:
        pass
    else:
        if is_blank:
            before = len(list(group))

    for is_blank, group in grouper:
        after = len(list(group)) if is_blank else 0

    return before, after


def main() -> int:
    """Entry point for the yapf-rangef command line tool.
    """
    if sys.stdin.isatty():
        sys.stderr.write("Error: yapf-rangef requires input from stdin\n")
        sys.stderr.write("Usage: yapf-rangef [yapf-options] < input.py > output.py\n")
        sys.stderr.write("   or: cat input.py | yapf-rangef [yapf-options] > output.py\n")
        return 1

    args = sys.argv[1:]
    return rangef(sys.stdin, sys.stdout, args)


if __name__ == '__main__':
    sys.exit(main())

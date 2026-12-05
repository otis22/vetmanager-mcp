#!/usr/bin/env python3
"""Check Git-tracked source for explanatory comments and preserve recognized directives."""

import argparse
import bisect
import io
import json
import re
import subprocess
import tokenize
from dataclasses import dataclass
from pathlib import Path

from mako import parsetree
from mako.exceptions import MakoException
from mako.lexer import Lexer
from tree_sitter import Language, Parser
from tree_sitter_language_pack import get_parser
import tree_sitter_bash
import yaml


SHEBANG = re.compile(rb"#![ \t]*(?:/usr/bin/env[ \t]+|/(?:bin|usr/bin|usr/local/bin)/)(python(?:3(?:\.\d+)?)?|bash|sh)$")
NOQA_CODES = rb"(?:A003|D401|E402|F401|N802)"
CODING = re.compile(rb"#[ \t]*coding[:=][ \t]*(?i:utf-8|utf8)")
PYTHON_DIRECTIVES = (
    re.compile(rb"# noqa: " + NOQA_CODES + rb"(?:,[ \t]*" + NOQA_CODES + rb")*"),
    re.compile(rb"# type: ignore(?:\[[\w-]+(?:,[ \t]*[\w-]+)*\])?"),
    re.compile(rb"# pragma: no (?:cover|branch)"),
)
SHELLCHECK = re.compile(rb"# shellcheck (?:disable|enable)=SC\d+(?:,SC\d+)*$")
DOCKER_DIRECTIVES = {
    b"syntax": re.compile(rb"[a-zA-Z0-9._:/@-]+"),
    b"escape": re.compile(rb"[\\`]"),
    b"check": re.compile(rb"(?:skip=(?:all|[A-Z][A-Za-z0-9]*(?:,[A-Z][A-Za-z0-9]*)*))(?:;error=(?:true|false))?|error=(?:true|false)"),
}
DOCKER_DIRECTIVE = re.compile(rb"#\s*(syntax|escape|check)\s*=\s*([^ \t#]+)$", re.I)
GITHUB_EXPRESSION = re.compile(rb"\$\{\{(?:'(?:[^']|'')*'|[^'}]|\}(?!\}))*\}\}")
BASH = Parser(Language(tree_sitter_bash.language()))
PARSERS = {name: get_parser(name) for name in ("yaml", "toml", "dockerfile")}


@dataclass(frozen=True)
class Comment:
    start: int
    end: int
    keep: bytes = b""


def kind_for_path(path: Path) -> str | None:
    if path.suffix in {".py", ".pyi"}:
        return "python"
    if path.suffix == ".sh" or path.parts[:2] == ("scripts", "git-hooks"):
        return "bash"
    if path.name.startswith("Dockerfile") or path.suffix == ".dockerfile":
        return "dockerfile"
    if path.suffix in {".yml", ".yaml"} and path.parts[0] not in {"artifacts", ".playwright-mcp"}:
        return "yaml"
    if path.suffix == ".toml":
        return "toml"
    if path.suffix == ".mako":
        return "mako"
    if path.suffix == ".ini" or path.name == ".coveragerc":
        return "ini"
    if path.name == ".env.example" or path.name.startswith(".env."):
        return "bash"
    if path.name in {".gitignore", ".dockerignore"} or path.name.endswith(".dockerignore"):
        return "ignore"
    if path.parts[0] == "requirements" and path.suffix == ".txt":
        return "requirements"
    return None


def nodes(root):
    pending = [root]
    while pending:
        node = pending.pop()
        yield node
        pending.extend(reversed(node.named_children))


def line_offsets(source: bytes) -> list[int]:
    return [0, *(match.end() for match in re.finditer(rb"\n", source))]


def keep_directive(kind: str, text: bytes, offset: int) -> bytes:
    text = text.rstrip()
    if kind in {"python", "bash"} and offset == 0 and SHEBANG.fullmatch(text):
        return text
    if kind == "python":
        for pattern in PYTHON_DIRECTIVES:
            if (match := pattern.match(text)) and (
                match.end() == len(text) or re.match(rb"[ \t]+(?:-|#|\xe2\x80\x94)", text[match.end():])
            ):
                return match.group()
    if kind == "bash" and SHELLCHECK.fullmatch(text):
        return text
    return b""


def python_comments(source: bytes, *, allow_preamble: bool = True):
    offsets = line_offsets(source)
    encoding, _ = tokenize.detect_encoding(io.BytesIO(source).readline)
    if encoding == "utf-8-sig":
        encoding = "utf-8"
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        row, col = token.start
        value = token.string.encode(encoding)
        start = offsets[row - 1] + len(token.line[:col].encode(encoding))
        if row == 1 and source.startswith(b"\xef\xbb\xbf"):
            start += 3
        keep = keep_directive("python", value, start if allow_preamble else -1)
        if allow_preamble and row <= 2 and not token.line[:col].strip():
            previous = source[:offsets[row - 1]].strip().removeprefix(b"\xef\xbb\xbf")
            if (not previous or previous.startswith(b"#")) and (coding := CODING.fullmatch(value.rstrip())):
                keep = coding.group()
        yield Comment(start, start + len(value), keep)


def yaml_mapping(node: yaml.Node | None) -> dict:
    if not isinstance(node, yaml.MappingNode):
        return {}
    return {key.value.casefold(): value for key, value in node.value if isinstance(key, yaml.ScalarNode)}


def shell_default(mapping: dict):
    defaults = yaml_mapping(mapping.get("defaults"))
    return yaml_mapping(defaults.get("run")).get("shell")


def yaml_actions_comments(source: bytes):
    offsets = line_offsets(source)
    document = yaml_mapping(yaml.compose(source))
    jobs = list(yaml_mapping(document.get("jobs")).values())
    composite = yaml_mapping(document.get("runs"))
    if getattr(composite.get("using"), "value", None) == "composite":
        jobs.append(document["runs"])
    for job_node in jobs:
        job = yaml_mapping(job_node)
        runner = getattr(job.get("runs-on"), "value", "")
        steps = job.get("steps")
        if not isinstance(steps, yaml.SequenceNode):
            continue
        for step_node in steps.value:
            step = yaml_mapping(step_node)
            if "run" not in step:
                continue
            shell = step.get("shell") or shell_default(job) or shell_default(document)
            if shell is None:
                if any(marker in str(runner).lower() for marker in ("windows", "${{")):
                    raise ValueError("unsupported Actions runner without explicit shell")
            elif not isinstance(shell, yaml.ScalarNode) or shell.value not in {"bash", "sh"}:
                raise ValueError("unsupported Actions shell")
            script_node = step["run"]
            if not isinstance(script_node, yaml.ScalarNode):
                raise ValueError("invalid Actions run scalar")
            script = script_node.value.encode()
            masked = GITHUB_EXPRESSION.sub(lambda match: re.sub(rb"[^\r\n]", b"v", match.group()), script)
            for comment in bash_comments(masked):
                original = script[comment.start:comment.end]
                if original.rstrip() == comment.keep:
                    continue
                if script_node.style == "|":
                    row = script_node.start_mark.line + 1 + script[:comment.start].count(b"\n")
                    end = offsets[row + 1] if row + 1 < len(offsets) else len(source)
                    found = source.find(original, offsets[row], end)
                    if found >= 0:
                        yield Comment(found, found + len(original), comment.keep)
                        continue
                search_start = offsets[script_node.start_mark.line]
                search_end = offsets[script_node.end_mark.line] if script_node.end_mark.line < len(offsets) else len(source)
                for length in range(len(original), 1, -1):
                    found = source.find(original[:length], search_start, search_end)
                    if found >= 0:
                        yield Comment(found, found + length, comment.keep)
                        break
                else:
                    end = offsets[script_node.start_mark.line + 1] if script_node.start_mark.line + 1 < len(offsets) else len(source)
                    yield Comment(search_start, end)


def bash_comments(source: bytes):
    root = BASH.parse(source).root_node
    if root.has_error:
        raise ValueError("Bash parser rejected source")
    for node in nodes(root):
        if node.type == "comment":
            yield Comment(node.start_byte, node.end_byte,
                          keep_directive("bash", node.text, node.start_byte))
        if node.type != "heredoc_redirect":
            continue
        start = next((child for child in node.named_children if child.type == "heredoc_start"), None)
        body = next((child for child in node.named_children if child.type == "heredoc_body"), None)
        if start is None or body is None:
            continue
        tag = start.text.strip(b"\"'")
        command = node.parent.child_by_field_name("body")
        name = command.child_by_field_name("name") if command is not None else None
        interpreter = name.text.rsplit(b"/", 1)[-1] if name is not None else b""
        shebang = body.text.split(b"\n", 1)[0]
        if interpreter in {b"python", b"python3"} or tag == b"HOOK" and SHEBANG.fullmatch(shebang) and b"python3" in shebang:
            embedded = python_comments(body.text)
        elif interpreter in {b"bash", b"sh"} or tag == b"VETMANAGER_MCP_REMOTE_INSTALL" or tag == b"HOOK" and SHEBANG.fullmatch(shebang):
            embedded = bash_comments(body.text)
        else:
            continue
        for comment in embedded:
            yield Comment(body.start_byte + comment.start, body.start_byte + comment.end, comment.keep)


def tree_comments(source: bytes, kind: str, actions: bool):
    root = PARSERS[kind].parse(source).root_node
    if root.has_error:
        raise ValueError(f"{kind} parser rejected source")
    next_directive = 0
    docker_directives = set()
    docker_shell = "sh"
    for node in nodes(root):
        if node.type == "comment":
            row = node.start_point.row
            keep = b""
            if kind == "dockerfile" and row == next_directive and (match := DOCKER_DIRECTIVE.fullmatch(node.text.rstrip())):
                key = match[1].lower()
                if key not in docker_directives and DOCKER_DIRECTIVES[key].fullmatch(match[2]):
                    docker_directives.add(key)
                    next_directive += 1
                    keep = node.text.rstrip()
            yield Comment(node.start_byte, node.end_byte, keep)
        if kind == "dockerfile" and node.type == "from_instruction":
            docker_shell = "sh"
        if kind == "dockerfile" and node.type == "shell_instruction":
            command = json.loads(node.text.split(maxsplit=1)[1])
            docker_shell = Path(command[0]).name
        if (kind == "dockerfile" and node.type == "shell_command"
                and node.parent.type in {"run_instruction", "cmd_instruction", "entrypoint_instruction"}):
            marker = next((child for child in nodes(node) if child.type == "heredoc_marker"), None)
            start, end = node.start_byte, node.end_byte
            if docker_shell in {"bash", "sh"}:
                parse = bash_comments
            elif docker_shell in {"python", "python3"}:
                parse = python_comments
            else:
                raise ValueError("unsupported Dockerfile shell")
            if marker is not None:
                block = node.next_named_sibling
                if block is None or block.type != "heredoc_block":
                    raise ValueError("Dockerfile RUN heredoc has no body")
                end = block.end_byte
                if not source[start:marker.start_byte].strip():
                    interpreter = source[marker.end_byte:node.end_byte].strip()
                    start, end = block.start_byte, block.named_children[-1].start_byte
                    if source[start:start + 1] == b"\n":
                        start += 1
                    first_line = source[start:end].split(b"\n", 1)[0]
                    if interpreter in {b"python", b"python3"} or b"python3" in first_line and SHEBANG.fullmatch(first_line):
                        parse = python_comments
                    elif interpreter not in {b"", b"bash", b"sh"}:
                        raise ValueError("unsupported Dockerfile RUN interpreter")
            for comment in parse(source[start:end]):
                yield Comment(start + comment.start, start + comment.end, comment.keep)
    if actions:
        yield from yaml_actions_comments(source)


def mako_python_end(source: bytes) -> int:
    offsets = line_offsets(source)
    previous = None
    for token in tokenize.tokenize(io.BytesIO(source).readline):
        if previous is not None and previous.string == "%" and token.string == ">" and previous.end == token.start:
            return offsets[previous.start[0] - 1] + len(previous.line[:previous.start[1]].encode())
        previous = token
    raise ValueError("unterminated Mako code")


def mako_comments(source: bytes, rendered_python: bool):
    offsets = line_offsets(source)
    lines = source.decode().splitlines()
    pending = list(Lexer(source.decode()).parse().nodes)
    generated = bytearray(re.sub(rb"[^\r\n]", b" ", source))
    while pending:
        node = pending.pop()
        pending.extend(getattr(node, "nodes", ()))
        if not isinstance(node, (parsetree.Comment, parsetree.Code, parsetree.Text, parsetree.Expression, parsetree.ControlLine)):
            continue
        start = offsets[node.lineno - 1] + len(lines[node.lineno - 1][:node.pos - 1].encode())
        if isinstance(node, parsetree.Text):
            text = node.content.encode()
            if rendered_python and source[start:start + len(text)] == text:
                generated[start:start + len(text)] = text
        elif isinstance(node, parsetree.Code):
            start += 3 if source[start:].startswith(b"<%!") else 2
            end = start + mako_python_end(source[start:])
            for comment in python_comments(source[start:end], allow_preamble=False):
                yield Comment(start + comment.start, start + comment.end, comment.keep)
        elif isinstance(node, (parsetree.Expression, parsetree.ControlLine)):
            text = node.text.encode()
            start = source.find(text, start)
            if start < 0:
                raise ValueError("could not locate Mako expression")
            for comment in python_comments(text, allow_preamble=False):
                yield Comment(start + comment.start, start + comment.end, comment.keep)
        elif source[start:].startswith(b"<%doc>"):
            end = source.index(b"</%doc>", start) + len(b"</%doc>")
            yield Comment(start, end)
        else:
            end = offsets[node.lineno] - 1 if node.lineno < len(offsets) else len(source)
            yield Comment(start, end)
    if rendered_python:
        yield from python_comments(bytes(generated))


def line_comments(source: bytes, kind: str):
    pattern = {
        "ini": rb"^[ \t]*([#;].*)",
        "ignore": rb"^(#.*)",
        "requirements": rb"(?:^|[ \t]+)(#.*)",
    }[kind]
    for start in line_offsets(source):
        end = source.find(b"\n", start)
        end = len(source) if end < 0 else end
        if match := re.search(pattern, source[start:end]):
            yield Comment(start + match.start(1), start + match.end(1))


def comments(path: Path, source: bytes):
    kind = kind_for_path(path)
    if kind is None:
        first_line = source.split(b"\n", 1)[0]
        if match := SHEBANG.fullmatch(first_line):
            kind = "python" if match[1].startswith(b"python") else "bash"
        elif first_line.startswith(b"#!"):
            raise ValueError("unsupported executable source interpreter")
    if kind == "python":
        yield from python_comments(source)
    elif kind == "bash":
        yield from bash_comments(source)
    elif kind in PARSERS:
        actions = path.parts[:2] == (".github", "workflows") or path.name in {"action.yml", "action.yaml"}
        yield from tree_comments(source, kind, actions)
    elif kind == "mako":
        yield from mako_comments(source, path.name.endswith(".py.mako"))
    elif kind is not None:
        yield from line_comments(source, kind)


def tracked_sources(repo: Path):
    entries = subprocess.check_output(["git", "-C", repo, "ls-files", "--stage", "-z"])
    paths = set()
    for entry in entries.split(b"\0"):
        if entry:
            details, name = entry.split(b"\t", 1)
            path = Path(name.decode())
            if kind_for_path(path) is not None or details.startswith(b"100755 "):
                paths.add(path)
    yield from sorted(paths)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    repo = parser.parse_args().repo
    failed = False
    for path in tracked_sources(repo):
        absolute = repo / path
        try:
            if absolute.is_symlink():
                raise ValueError("source symlink")
            source = absolute.read_bytes()
            offsets = line_offsets(source)
            for comment in comments(path, source):
                if source[comment.start:comment.end].rstrip() != comment.keep:
                    line = bisect.bisect_right(offsets, comment.start)
                    print(f"{path}:{line}: поясняющий комментарий")
                    failed = True
        except (ValueError, SyntaxError, OSError, MakoException, yaml.YAMLError, tokenize.TokenError):
            print(f"{path}: не удалось разобрать исходник")
            failed = True
    if not failed:
        print("Проверка комментариев пройдена.")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())

import ast
import os
from collections import Counter
from typing import Dict, Iterable, List, Optional, Set
import networkx as nx
from dotenv import load_dotenv
import google.generativeai as genai

from backend.utils.github_utils import get_repo_tree, get_file_content, get_repo_issues


# Load environment variables (Gemini API key)
load_dotenv()
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))

MODEL_NAME = "gemini-2.0-flash"
MAX_FILE_BYTES = 80_000
MAX_SUMMARY_FILES = 12
MAX_GRAPH_FILES = 40
MAX_STRUCTURE_ENTRIES = 60
MAX_STRUCTURE_DEPTH = 3


def summarize_file_content(file_path: str, content: str) -> str:
    """
    Uses Gemini to summarize each file's purpose in beginner-friendly language.
    """
    try:
        prompt = (
            "You are a staff engineer creating a beginner-friendly guide for new contributors. "
            f"Explain the role of `{file_path}` in at most 4 short bullet points. "
            "Highlight how the file fits into the overall repo, important functions/classes, "
            "and any setup or extension tips. Keep language simple.\n\n"
            f"{content[:6000]}"
        )

        model = genai.GenerativeModel(MODEL_NAME)
        result = model.generate_content(prompt)

        return result.text.strip()
    except Exception as e:
        message = str(e)
        lowered = message.lower()
        if "quota" in lowered or "429" in message:
            return "(summary unavailable – Gemini quota exceeded)"
        return f"(summary unavailable – {message})"


def _describe_path(path: str, is_dir: bool) -> str:
    """
    Provide short inline descriptions for well-known files/dirs.
    """
    lower = path.lower()
    name = path.split("/")[-1].lower()

    if is_dir:
        if name in {"src", "app", "core"}:
            return "Application source code"
        if name in {"docs", "doc"}:
            return "Documentation"
        if name in {"tests", "test"}:
            return "Automated tests"
        if "config" in name or name in {"config", "configs"}:
            return "Configuration"
        if name == ".github":
            return "GitHub workflows"
        if name == "scripts":
            return "Utility scripts"
        if name == "examples":
            return "Usage examples"
        if name == "public":
            return "Static assets"
        if name == "data":
            return "Datasets"
        return ""

    if name == "readme.md":
        return "Project documentation"
    if name == "requirements.txt":
        return "Python dependencies"
    if name == "pyproject.toml":
        return "Project metadata and deps"
    if name == "package.json":
        return "JavaScript metadata and deps"
    if name in {"dockerfile", "docker-compose.yml", "docker-compose.yaml"}:
        return "Container setup"
    if name == ".gitignore":
        return "Ignored files list"
    if name == ".pre-commit-config.yaml":
        return "Pre-commit hooks"
    if name.endswith((".rst", ".md")) and "changelog" in name:
        return "Changelog"
    if name == "makefile":
        return "Developer commands"
    if name == "setup.cfg":
        return "Tooling configuration"
    if name.endswith(".env"):
        return "Environment variables"
    if name.endswith((".yml", ".yaml")) and "workflow" in lower:
        return "CI workflow"
    return ""


def _build_project_structure(file_items: List[Dict], repo_name: Optional[str]) -> str:
    tree: Dict[str, Dict] = {}

    def ensure_node(parent: Dict, part: str, is_dir: bool) -> Dict:
        node = parent.setdefault(part, {"children": {}, "is_dir": True})
        if not is_dir:
            node["is_dir"] = False
        return node

    for item in file_items:
        parts = item["path"].split("/")
        parent = tree
        for idx, part in enumerate(parts):
            is_last = idx == len(parts) - 1
            node = ensure_node(parent, part, not is_last)
            parent = node.setdefault("children", {})

    lines: List[str] = [repo_name or "Repository"]
    total_rendered = 0

    def walk(node_dict: Dict[str, Dict], prefix: str = "", depth: int = 0, parent_path: str = "") -> None:
        nonlocal total_rendered
        if depth >= MAX_STRUCTURE_DEPTH:
            lines.append(f"{prefix}└── …")
            return

        items = sorted(
            node_dict.items(),
            key=lambda item: (0 if item[1]["is_dir"] else 1, item[0].lower()),
        )

        for idx, (name, info) in enumerate(items):
            is_last = idx == len(items) - 1
            connector = "└──" if is_last else "├──"
            current_path = f"{parent_path}/{name}" if parent_path else name
            desc = _describe_path(current_path, info["is_dir"])
            suffix = f"  # {desc}" if desc else ""
            marker = "/" if info["is_dir"] else ""
            lines.append(f"{prefix}{connector} {name}{marker}{suffix}")
            total_rendered += 1
            if total_rendered >= MAX_STRUCTURE_ENTRIES:
                lines.append(f"{prefix}    …")
                return
            if info["is_dir"] and info.get("children"):
                child_prefix = f"{prefix}{'    ' if is_last else '│   '}"
                walk(info["children"], child_prefix, depth + 1, current_path)
                if total_rendered >= MAX_STRUCTURE_ENTRIES:
                    return

    walk(tree)
    return "\n".join(lines)


def _is_summary_candidate(path: str) -> bool:
    lower = path.lower()
    name = lower.split("/")[-1]
    if name.startswith(".") and "env" in name:
        return True
    if name.startswith("readme"):
        return True
    if name in {"contributing.md", "contributing.rst", "changelog.md", "docs.md"}:
        return True
    if name in {"main.py", "app.py", "server.py", "manage.py"}:
        return True
    if name in {"index.md", "overview.md", "getting-started.md"}:
        return True
    if name in {"requirements.txt", "pyproject.toml", "setup.cfg", "poetry.lock"}:
        return True
    if name in {
        "package.json",
        "pnpm-lock.yaml",
        "yarn.lock",
        "package-lock.json",
        "dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "makefile",
    }:
        return True
    if lower.endswith((".md", ".rst", ".txt")) and "guide" in lower:
        return True
    if lower.endswith((".md", ".rst")) and lower.count("/") <= 4:
        return True
    if lower.endswith(".py") and ("config" in lower or "settings" in lower or lower.endswith("__init__.py")):
        return True
    if lower.endswith((".yml", ".yaml", ".toml", ".ini", ".cfg")):
        return "config" in lower or "workflow" in lower or "settings" in lower
    if lower.endswith(".py"):
        return lower.count("/") <= 4
    if lower.endswith((".js", ".ts", ".tsx", ".go", ".rs", ".java", ".kt", ".rb", ".swift", ".c", ".cpp", ".cs")):
        return lower.count("/") <= 3
    return False


def _select_files(file_items: List[Dict], predicate, limit: int) -> List[str]:
    candidates = []
    for item in file_items:
        if item.get("type") != "blob":
            continue
        if item.get("size", 0) > MAX_FILE_BYTES:
            continue
        path = item["path"]
        if predicate(path):
            priority = 0
            lower = path.lower()
            if lower.startswith("readme"):
                priority = -2
            elif lower.endswith(("main.py", "app.py")):
                priority = -1
            elif "/" not in path:
                priority = 0
            else:
                priority = 1
            candidates.append((priority, len(path), path))

    candidates.sort()
    selected = [path for _, _, path in candidates[:limit]]
    if selected:
        return selected

    # fallback to first text/code files if no predicate matches (ensures new repos still get summaries)
    fallback_exts = (
        ".md",
        ".rst",
        ".txt",
        ".py",
        ".js",
        ".ts",
        ".tsx",
        ".go",
        ".rb",
        ".rs",
        ".java",
    )
    fallback = []
    for item in file_items:
        if item.get("type") != "blob":
            continue
        if item.get("size", 0) > MAX_FILE_BYTES:
            continue
        path = item["path"]
        if path.lower().endswith(fallback_exts):
            fallback.append(path)
    return fallback[:limit]


def _fetch_file_contents(path_index: Dict[str, Dict], paths: Iterable[str]) -> Dict[str, str]:
    contents = {}
    for path in paths:
        item = path_index.get(path)
        if not item:
            continue
        content = get_file_content(item["download_url"])
        if content:
            contents[path] = content
    return contents


def _path_to_module(path: str) -> Optional[str]:
    if not path.endswith(".py"):
        return None
    module = path[:-3].replace("/", ".")
    if module.endswith("__init__"):
        module = module[: -len("__init__")]
        if module.endswith("."):
            module = module[:-1]
    return module or None


def _resolve_module(module_name: str, module_map: Dict[str, str]) -> Optional[str]:
    if not module_name:
        return None
    parts = module_name.split(".")
    while parts:
        candidate = ".".join(parts)
        if candidate in module_map:
            return module_map[candidate]
        parts.pop()
    return None


def _extract_internal_imports(
    source: str, current_module: Optional[str], module_map: Dict[str, str]
) -> Set[str]:
    targets: Set[str] = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return targets

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                resolved = _resolve_module(alias.name, module_map)
                if resolved:
                    targets.add(resolved)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level and current_module:
                parent_parts = current_module.split(".")[:-node.level]
                module = ".".join([p for p in parent_parts if p] + ([module] if module else []))

            if not node.names:
                resolved = _resolve_module(module, module_map)
                if resolved:
                    targets.add(resolved)
                continue

            for alias in node.names:
                candidate = module
                if alias.name and alias.name != "*":
                    candidate = ".".join(filter(None, [module, alias.name]))
                resolved = _resolve_module(candidate, module_map)
                if not resolved:
                    resolved = _resolve_module(module, module_map)
                if resolved:
                    targets.add(resolved)
    return targets


def _build_import_graph(py_contents: Dict[str, str]) -> nx.DiGraph:
    graph = nx.DiGraph()
    if not py_contents:
        return graph

    module_map = {}
    for path in py_contents:
        module = _path_to_module(path)
        if module:
            module_map[module] = path

    for path in py_contents:
        graph.add_node(path)

    for path, source in py_contents.items():
        module = _path_to_module(path)
        imports = _extract_internal_imports(source, module, module_map)
        for target in imports:
            graph.add_edge(path, target)

    return graph


def _summarize_graph(graph: nx.DiGraph) -> str:
    if graph.number_of_nodes() == 0:
        return "Python import graph could not be derived (no Python files detected or parsing failed)."

    in_degree = sorted(graph.in_degree(), key=lambda x: x[1], reverse=True)[:5]
    out_degree = sorted(graph.out_degree(), key=lambda x: x[1], reverse=True)[:5]

    lines = [
        f"Modules analyzed: {graph.number_of_nodes()} | Internal import edges: {graph.number_of_edges()}",
    ]

    if in_degree:
        lines.append("Core building blocks (imported most):")
        lines.extend([f"  • {path} ← {count} internal references" for path, count in in_degree if count > 0])

    if out_degree:
        lines.append("Orchestrators (import the most modules):")
        lines.extend([f"  • {path} → {count} internal imports" for path, count in out_degree if count > 0])

    return "\n".join(lines)


def _top_level_overview(file_items: List[Dict]) -> str:
    top_dirs = []
    for item in file_items:
        parts = item["path"].split("/")
        if len(parts) > 1:
            top_dirs.append(parts[0])
    if not top_dirs:
        return "Single-module repo — start with the README and main Python files."

    counts = Counter(top_dirs).most_common(5)
    lines = ["Most populated top-level directories:"]
    for name, count in counts:
        lines.append(f"  • {name}/ ({count} files)")
    return "\n".join(lines)


def _detect_structural_hints(file_items: List[Dict]) -> Dict[str, List[str]]:
    """
    Scan the repo tree for well-known paths we might reference even if they
    were not summarized.
    """
    hints = {
        "entrypoints": [],
        "configs": [],
        "docs": [],
        "tests": [],
        "scripts": [],
    }

    for item in file_items:
        path = item["path"]
        lower = path.lower()
        if item.get("type") != "blob":
            continue

        if lower.endswith(("main.py", "app.py", "server.py", "manage.py", "wsgi.py", "asgi.py")):
            hints["entrypoints"].append(path)

        if any(token in lower for token in ("config", "settings", "env", ".env", "docker-compose", "compose.yml", "compose.yaml", "makefile", "pyproject.toml", "requirements.txt", "setup.cfg", "poetry.lock")):
            hints["configs"].append(path)

        if lower.startswith("docs") or lower.startswith("doc"):
            hints["docs"].append(path.split("/")[0])

        if lower.startswith("tests") or "/tests" in lower:
            hints["tests"].append(path.split("/")[0])

        if lower.startswith("scripts") or "/scripts" in lower:
            hints["scripts"].append(path.split("/")[0])

    # Deduplicate directory hints
    for key in ("docs", "tests", "scripts"):
        hints[key] = sorted(set(hints[key]))

    return hints


def _build_learning_path(file_summaries: Dict[str, str], file_items: List[Dict]) -> List[str]:
    steps = []
    readme = next((path for path in file_summaries if path.lower().startswith("readme")), None)
    if readme:
        steps.append(f"Begin with `{readme}` to understand goals, setup, and contribution etiquette.")

    for target in ["requirements.txt", "pyproject.toml"]:
        if target in file_summaries:
            steps.append(f"Install dependencies defined in `{target}` and try running the project locally.")
            break

    for main_entry in ["main.py", "app.py", "server.py", "manage.py"]:
        matching = next((path for path in file_summaries if path.endswith(main_entry)), None)
        if matching:
            steps.append(f"Walk through `{matching}` to see how the application boots and routes requests.")
            break

    config = next((path for path in file_summaries if "config" in path.lower() or "settings" in path.lower()), None)
    if config:
        steps.append(f"Skim `{config}` to learn how environments, secrets, or feature flags are configured.")

    additional = [path for path in file_summaries if path not in {readme, config} and not path.endswith(("requirements.txt", "pyproject.toml"))]
    for path in additional[:3]:
        steps.append(f"Inspect `{path}` to see how it collaborates with other modules.")

    structural_hints = _detect_structural_hints(file_items)

    if structural_hints["entrypoints"]:
        entry = structural_hints["entrypoints"][0]
        if all(entry not in step for step in steps):
            steps.append(f"Trace the runtime entrypoint in `{entry}` to see how the application boots.")

    if structural_hints["configs"]:
        config_hint = structural_hints["configs"][0]
        if all(config_hint not in step for step in steps):
            steps.append(f"Review `{config_hint}` to understand configuration, secrets, or tooling expectations.")

    if structural_hints["docs"]:
        docs_dir = structural_hints["docs"][0]
        steps.append(f"Browse `{docs_dir}/` for walkthroughs and API examples geared toward newcomers.")

    if structural_hints["tests"]:
        tests_dir = structural_hints["tests"][0]
        steps.append(f"Read tests inside `{tests_dir}/` to learn the project's expectations and edge cases.")

    if structural_hints["scripts"]:
        scripts_dir = structural_hints["scripts"][0]
        steps.append(f"Check `{scripts_dir}/` for helper commands (seed data, linting, deployment).")

    if not steps:
        steps.append("Explore the repository from the README outward, following imports between modules.")

    return steps


def create_repo_roadmap(repo_url: str) -> str:
    """
    Fetches repo data and builds a text-based learning roadmap.
    """
    repo_payload = get_repo_tree(repo_url)
    if not repo_payload or "tree" not in repo_payload:
        return "❌ Could not fetch repo contents. Please check the URL."

    file_items = [item for item in repo_payload["tree"] if item.get("type") == "blob"]
    if not file_items:
        return "❌ This repository does not expose any files via the GitHub API."

    path_index = {item["path"]: item for item in file_items}

    summary_paths = _select_files(file_items, _is_summary_candidate, MAX_SUMMARY_FILES)
    python_paths = _select_files(file_items, lambda path: path.endswith(".py"), MAX_GRAPH_FILES)

    target_paths = list({*summary_paths, *python_paths})
    file_contents = _fetch_file_contents(path_index, target_paths)

    file_summaries = {}
    for path in summary_paths:
        content = file_contents.get(path)
        if not content:
            continue
        print(f"Summarizing: {path}")
        summary = summarize_file_content(path, content).strip()
        if not summary or summary.startswith("("):
            continue
        file_summaries[path] = summary

    python_contents = {path: file_contents[path] for path in python_paths if path in file_contents}
    import_graph = _build_import_graph(python_contents)
    graph_summary = _summarize_graph(import_graph)

    overview = _top_level_overview(file_items)
    learning_steps = _build_learning_path(file_summaries, file_items)
    project_structure = _build_project_structure(file_items, repo_payload.get("repo"))
    issues = get_repo_issues(repo_url)

    sections = []
    sections.append("🏗️ Repo Snapshot")
    sections.append(
        "\n".join(
            [
                f"Repository: {repo_payload.get('owner')}/{repo_payload.get('repo')}",
                f"Default branch: {repo_payload.get('default_branch')}",
                f"Primary language: {repo_payload.get('language')}",
                f"Description: {repo_payload.get('description') or 'No description provided.'}",
                f"Stars: {repo_payload.get('stars')} | Watchers: {repo_payload.get('watchers')} | Open issues: {repo_payload.get('open_issues_count')}",
                overview,
            ]
        )
    )

    sections.append("\n🧭 Suggested Learning Path")
    for idx, step in enumerate(learning_steps, start=1):
        sections.append(f"{idx}. {step}")

    if project_structure:
        sections.append("\n📂 Project Structure")
        sections.append(f"```text\n{project_structure}\n```")

    if file_summaries:
        sections.append("\n📘 Key Files Explained")
        for path, summary in file_summaries.items():
            sections.append(f"{path}\n{summary}\n")

    sections.append("\n🕸️ Architecture Knowledge Map")
    sections.append(graph_summary)

    if issues:
        sections.append("\n🧩 Beginner-Friendly Issues")
        for issue in issues:
            summary = issue.get("body", "").replace("\n", " ")
            sections.append(f"- {issue['title']} ({', '.join(issue['labels'])}) → {issue['url']}\n  {summary}")
    else:
        sections.append("\n🧩 Beginner-Friendly Issues\nNo labelled 'good first issue' or 'help wanted' tickets were found.")

    roadmap_text = "\n".join(sections)

    output_path = "output/roadmap.txt"
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(roadmap_text)

    return roadmap_text


# Backward compatibility so `uvicorn backend.main:app` continues to work
try:
    from backend.app import app as app  # noqa: E402
except Exception:  # pragma: no cover - only for deployment shims
    app = None

import os
from urllib.parse import urlparse

import requests


GITHUB_API_BASE = "https://api.github.com"
RAW_BASE = "https://raw.githubusercontent.com"


def _auth_headers():
    """
    Shared headers, includes auth when a GitHub token is present.
    """
    headers = {"Accept": "application/vnd.github+json"}
    token = os.getenv("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _parse_repo(repo_url):
    """
    Returns (owner, repo) tuple from a GitHub URL.
    """
    parsed = urlparse(repo_url)
    path = parsed.path.strip("/")
    parts = path.split("/")
    if len(parts) < 2:
        raise ValueError("Invalid GitHub repository URL.")
    return parts[-2], parts[-1]


def get_repo_metadata(repo_url):
    """
    Fetches basic repo metadata (default branch, description, stats).
    """
    owner, repo = _parse_repo(repo_url)
    api_url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}"
    response = requests.get(api_url, headers=_auth_headers(), timeout=20)
    response.raise_for_status()
    data = response.json()
    return {
        "owner": owner,
        "repo": repo,
        "default_branch": data.get("default_branch", "main"),
        "description": data.get("description") or "",
        "stars": data.get("stargazers_count", 0),
        "watchers": data.get("subscribers_count", 0),
        "open_issues_count": data.get("open_issues_count", 0),
        "html_url": data.get("html_url"),
        "language": data.get("language"),
    }


def get_repo_tree(repo_url):
    """
    Fetches the repository tree (all files/folders) using the GitHub git/trees API.
    """
    try:
        metadata = get_repo_metadata(repo_url)
    except requests.RequestException as exc:
        print(f"Error fetching metadata: {exc}")
        return None

    owner = metadata["owner"]
    repo = metadata["repo"]
    branch = metadata["default_branch"]
    tree_url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/git/trees/{branch}"
    params = {"recursive": "1"}

    try:
        response = requests.get(tree_url, headers=_auth_headers(), params=params, timeout=20)
        response.raise_for_status()
        tree_payload = response.json().get("tree", [])
        enhanced_tree = []
        for item in tree_payload:
            if item.get("type") != "blob":
                enhanced_tree.append(item)
                continue
            path = item["path"]
            download_url = f"{RAW_BASE}/{owner}/{repo}/{branch}/{path}"
            enhanced_tree.append({**item, "download_url": download_url})

        metadata["tree"] = enhanced_tree
        return metadata
    except requests.RequestException as exc:
        print(f"Error fetching repo tree: {exc}")
        return None


def get_file_content(download_url):
    """
    Given a download URL of a file, returns its plain text content.
    """
    try:
        response = requests.get(download_url, headers=_auth_headers(), timeout=20)
        response.raise_for_status()
        return response.text
    except requests.exceptions.RequestException as e:
        print(f"Error fetching file: {e}")
        return ""


def get_repo_issues(repo_url):
    """
    Fetches beginner-friendly issues from the given repo.
    Looks for 'good first issue' and 'help wanted' labels.
    """
    try:
        owner, repo = _parse_repo(repo_url)
    except ValueError as exc:
        print(exc)
        return []

    issues_url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/issues"
    params = {"state": "open", "per_page": 15}

    try:
        response = requests.get(issues_url, headers=_auth_headers(), params=params, timeout=20)
        response.raise_for_status()
        issues = response.json()

        beginner_issues = []
        for issue in issues:
            if "pull_request" in issue:
                continue  # skip PRs
            labels = [label["name"].lower() for label in issue.get("labels", [])]
            if "good first issue" in labels or "help wanted" in labels:
                beginner_issues.append(
                    {
                        "title": issue["title"],
                        "url": issue["html_url"],
                        "labels": labels,
                        "body": (issue.get("body") or "")[:280],
                    }
                )

        return beginner_issues
    except requests.RequestException as e:
        print(f"Error fetching issues: {e}")
        return []

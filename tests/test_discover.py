from arena import discover


def test_candidates_have_a_license_and_a_model_no_manifest_has():
    def repo(name, license="MIT"):
        return {
            "full_name": name,
            "license": license and {"spdx_id": license},
            "default_branch": "main",
            "stargazers_count": 3,
            "pushed_at": "2026-12-01T00:00:00Z",
        }

    trees = {"a/good": ["M.tla", "M.cfg", "x/N.cfg"], "a/bare": ["M.tla", "setup.cfg"]}

    def api(path):
        if path.startswith("search/"):
            return {"items": [repo("a/good"), repo("a/bare"), repo("a/unlicensed", None), repo("A/Known")]}
        return {"tree": [{"path": p} for p in trees[path.split("/git/")[0].removeprefix("repos/")]]}

    assert discover.candidates(api, {"a/known"}, 10) == [
        {"repo": "a/good", "license": "MIT", "stars": 3, "pushed": "2026-12-01", "models": 1}
    ]

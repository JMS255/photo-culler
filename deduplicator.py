import logging

log = logging.getLogger(__name__)

_CATEGORY_RANK = {"deliver": 2, "maybe": 1, "reject": 0}


def group_by_similarity(scored_photos: list[dict], threshold: int) -> list[list[dict]]:
    """
    Groups visually similar photos (burst shots) using perceptual hash distance.

    scored_photos: list of dicts — each has 'path', 'category', 'score', 'metrics'
    threshold:     max hash distance to consider two photos the same burst

    Returns a list of groups sorted best-first within each group.
    The first item in each group is the keeper; the rest are duplicates.
    """
    n = len(scored_photos)
    if n == 0:
        return []

    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        px, py = find(x), find(y)
        if px != py:
            parent[px] = py

    hashes = [p["metrics"].get("phash") for p in scored_photos]

    window = 15
    for i in range(n):
        if hashes[i] is None:
            continue
        for j in range(i + 1, min(i + window + 1, n)):
            if hashes[j] is None:
                continue
            if hashes[i] - hashes[j] <= threshold:
                union(i, j)

    group_map: dict[int, list[int]] = {}
    for i in range(n):
        group_map.setdefault(find(i), []).append(i)

    groups = []
    for indices in group_map.values():
        group = [scored_photos[i] for i in indices]
        # Best first: deliver > maybe > reject, then by score
        group.sort(
            key=lambda p: (
                _CATEGORY_RANK.get(p["category"], 0),
                p["score"],
            ),
            reverse=True,
        )
        groups.append(group)

    total_dupes = n - len(groups)
    if total_dupes > 0:
        log.info(
            "Burst detection: %d photos → %d unique shots (%d duplicates set aside)",
            n, len(groups), total_dupes,
        )

    return groups

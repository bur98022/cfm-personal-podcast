"""Episode metadata shared by the weekly generator, ID3 tags, and RSS."""

LEGACY_TITLES = (
    "Big Picture & Context",
    "Scripture Walkthrough",
    "Doctrines & Principles",
    "Modern Life Application",
)
NEW_TITLES = (
    "Context & Scripture Walkthrough",
    "Gospel Principles & Everyday Application",
)


def episode_titles(curriculum_year: int) -> tuple[str, ...]:
    return NEW_TITLES if curriculum_year == 2027 else LEGACY_TITLES


def title_for_code(curriculum_year: int, code: str) -> str:
    titles = dict(zip((f"E{i:02d}" for i in range(1, 1 + len(episode_titles(curriculum_year)))),
                      episode_titles(curriculum_year)))
    return titles.get(code, code)


def expected_mp3_names(curriculum_year: int, week: int) -> set[str]:
    return {f"W{week:02d}_E{i:02d}.mp3"
            for i in range(1, 1 + len(episode_titles(curriculum_year)))}

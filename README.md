# CFM Personal Podcast

Independent weekly audio companion for Come, Follow Me home and family study.

The 2027 New Testament format starts on **December 28, 2026** with Matthew 1 and Luke 1. Dates and lesson links come from the [official Church manual](https://www.churchofjesuschrist.org/study/manual/come-follow-me-for-home-and-church-new-testament-2027?lang=eng). Lesson URLs are mapped from the dated schedule, not inferred from week numbers: the March 22 Easter lesson uses /14; March 29 uses /13. The 2026 curriculum and its four-episode format are retained for the remaining 2026 lessons and historical reruns.

Starting with the 2027 curriculum:
1. **Context & Scripture Walkthrough**
2. **Gospel Principles & Everyday Application**

The generator checks scripts for Word of Wisdom–consistent everyday examples without removing relevant biblical or historical references. Both MP3s must measure 9–11 minutes before publication; the workflow saves no partial pair. New RSS entries point to the official lesson. Prior audio, feed URLs, and episode IDs are not migrated.

## Preview the first week without publishing

1. In GitHub, open **Actions → Weekly CFM Personal Podcast → Run workflow**.
2. Select the update branch or main if already merged. Set `target_start_date` to `2026-12-28`, turn on `dry_run`, and leave `force_regenerate` off unless the target week is already published and a fresh preview is needed.
3. Download the `cfm-week-preview` artifact. Listen to both episodes and verify that they cover distinct parts of the lesson. This preview uses the existing OpenAI secret but never commits media or RSS.
4. Merge the update before the existing scheduled run for week one. Do not manually publish week one early. The existing schedule and Chicago week selection are unchanged.

Offline checks: `python -m unittest discover -s tests -v` (dependencies in `requirements.txt`; audio checks require FFmpeg and FFprobe).

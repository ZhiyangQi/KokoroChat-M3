# Prompts

Prompts used to build parts of KokoroChat-M³ with GPT-6.2 Sol (OpenAI Batch API; reasoning effort `medium` for cleaning, `low` for translation).

| File | Used for |
|---|---|
| [`kebatori_prompt_ja.txt`](kebatori_prompt_ja.txt) | Making `text_clean` from the verbatim transcript: fillers, backchannels and disfluencies are deleted, and speech-recognition errors are corrected from the context; every correction is returned in `fixes` |
| [`kebatori_redo_note_ja.txt`](kebatori_redo_note_ja.txt) | Added to the end of the cleaning prompt when utterances that failed the checks are redone (see Checks) |
| [`translation_prompt.txt`](translation_prompt.txt) | Machine translation of `text_clean` (in preparation). `{LANGUAGE}` and `{REGISTER}` are filled in from `translation_languages.json` |
| [`translation_languages.json`](translation_languages.json) | Target languages (English, Chinese, Korean, Spanish, French, German, Hindi) and the register instruction for each. The Chinese instruction was made stricter (您 unless the original is casual) after the 10 preview sessions were translated; in the preview, C10-S2 and C10-S3 use 你 |

**Input.** One session per request, one utterance per line: `ID<TAB>speaker<TAB>text` (speaker: カウンセラー or クライエント). For cleaning, backchannel-only utterances are included as context, marked （相づち）, and are not returned. For translation, the input starts with two lines giving the gender of the counselor and of the client (`# counselor: female`, `# client: male`), followed by the utterances whose `text_clean` is not empty.

**Output.** JSON with structured outputs: `{"utterances": [{"id": <int>, "text": <string>}]}` for translation, and the same with `"fixes": [{"from": <string>, "to": <string>}]` for cleaning.

**Checks.** Cleaning: every utterance ID is returned; after undoing the listed corrections and ignoring punctuation (、。？！「」), the cleaned text is a subsequence of the verbatim text; each correction is short (up to 20 characters), its `from` occurs in the verbatim text, and no `[NAME_n]` tag is changed or lost. Utterances that fail are redone once: the session's request then holds only the 25 lines before and after each of them, the failed utterances are marked 【対象】, and `kebatori_redo_note_ja.txt` is added to the prompt. Utterances that fail again keep the verbatim text. Backchannel-only utterances are handled by the program, not the prompt: they are emptied, except that one word is kept when the utterance comes after the other person has finished an utterance of 20 characters or more. Translation: every utterance ID is returned with a non-empty translation that keeps every `[NAME_n]` tag.

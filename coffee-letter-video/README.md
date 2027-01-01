# Coffee Letter follow-up video

One property file in, one finished vertical video out:

```
python3 render.py properties/123-main.json
```

It takes about a minute. The video lands wherever `output_path` says.

## One-time setup

1. Install Python 3.9 or newer and FFmpeg (`brew install ffmpeg` on a Mac).
2. In this folder, run `python3 -m pip install -r requirements.txt`.
3. See the sample: `python3 render.py sample/sample-property.json`. Every number in it is made up, and it is stamped SAMPLE DATA.
4. Record your two clips (below) and save them as `clips/opener.mp4` and `clips/closer.mp4`. iPhone `.mov` files work too; just match the name in the property file.
5. Edit `clips/opener.txt` and `clips/closer.txt` to match the words you actually said. These become the captions.

## Each new homeowner

1. Copy `sample/sample-property.json` into `properties/` and rename it.
2. Delete the `"sample"` and `"_note"` lines and replace everything else.
3. Run the command at the top, then watch the whole video before you text it.

| Field | What goes in it |
|---|---|
| `address` | `"123 Main Street, Kingwood, TX 77345"`. The part before the first comma is shown large. |
| `subdivision` | Used under the address and in the card title |
| `off_market_date` | `"2026-03-14"`. Shows as "March 2026". |
| `front_photo` | Path to a JPG or PNG. Use a photo you took or have permission to use. Old listing photos usually belong to the photographer or the previous brokerage. |
| `stats` | 3 or 4 label and value pairs, shown exactly as typed |
| `opener_clip`, `closer_clip` | `"clips/opener.mp4"` and `"clips/closer.mp4"` |
| `output_path` | `"output/123-main.mp4"` |
| `stats_source` | Optional small line under the card, such as `"HAR MLS, as of December 31, 2026"` |
| `photo_focus` | Optional. 0 keeps the left of the photo, 1 keeps the right. The default is 0.5. |

Paths start from this folder.

## Recording the clips

- Hold the phone upright, and keep your chin above the lower third, where captions sit.
- Trim dead air from both ends on your phone first.
- At a natural pace the full closer script runs closer to 25 seconds than 18. For a total under 38 seconds, this version fits in about 20:

```
I'm doing a few 10-minute interviews with local homeowners whose homes came off the market in the past year. No pitch. I just want to hear what felt frustrating or missing from your side, so I can do a better job for sellers. If you're open to a quick call next week, text me a day and time.
```

"In the past year" also stays true longer than "last year", so you can reuse the clip.

## Fixing caption timing

Captions are timed from your script and the pauses in your voice. Each render saves the timing next to the video, for example `output/closer.captions.srt`. To adjust it, copy that file to `clips/closer.srt` and edit it. An `.srt` in `clips/` is used instead of the `.txt`.

## File size

Videos stay under 14.5 MB, which suits iMessage. Android and green-bubble texts often have a much lower limit, so make a smaller copy for those:

```
python3 render.py properties/123-main.json --max-mb 3
```

## What it refuses to do

It stops and tells you why if it finds a missing stat, a leftover blank, a long dash, "CMA", "past client", a future date, a sample clip in a real video, or a clip with no sound. It cannot tell whether a number is correct, so check those against the MLS.

## Privacy

This GitHub repository is public. Property files, finished videos and your recorded clips are set to stay out of it, so keep your own backup of them.
Keep homeowner photos in `properties/` too, which is covered by the same rule.

## Files

`render.py` does the work. `tools/make_sample_assets.py` rebuilds the sample files and the music, which was generated for this project and needs no license. Fonts are Inter and Lora (open license, in `assets/fonts`).

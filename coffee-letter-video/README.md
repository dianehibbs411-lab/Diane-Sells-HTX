# Coffee Letter follow-up video

One unbroken recording of you, about 35 seconds. You open full screen, ease into a small corner bubble while the homeowner's own photos move behind you, then ease back to full screen for the close.

```
python3 render.py properties/123-main.json
```

It takes about a minute.

## One-time setup

1. Install Python 3.9 or newer and FFmpeg (`brew install ffmpeg` on a Mac).
2. In this folder, run `python3 -m pip install -r requirements.txt`.
3. Record the script below in one take and save it as `clips/diane.mp4`. You can reuse it for every homeowner. iPhone `.mov` files work too; just match the name in the property file.
4. Edit `clips/diane.txt` to match the words you actually said. It becomes the captions.

## The script

This is what ships in `clips/diane.txt`. Nothing in it is specific to one house, so one recording works for everyone.

> Hey, it's Diane. Hope you enjoyed the coffee. I just wanted to put a face to the name.
>
> I'd love 10 minutes to hear what happened with your home last time. What felt frustrating or missing from your side? No pitch and no sales talk.
>
> Here's what's happened around you since. I can also send you a neighborhood Super Stalker report, so you can quietly keep an eye on the area, even if you never plan to move.
>
> Text me a good time for a quick call, or just say the word if you'd like the report.

Three markers in the file control the picture. Keep them in this order, each right before the line where the change should happen:

| Marker | What happens |
|---|---|
| `[photos]` | You glide to the corner and their photos open up |
| `[stats]` | The stat pills float in |
| `[close]` | You glide back to full screen |

Recording tips: hold the phone upright, frame yourself from the chest up with your face in the top half, and pause briefly between paragraphs. Trim dead air from both ends.

## Each new homeowner

1. Copy `sample/sample-property.json` into `properties/` and rename it.
2. Delete the `"sample"` and `"_note"` lines and replace everything else.
3. Run the command at the top, then watch the whole video before you text it.

| Field | What goes in it |
|---|---|
| `address` | `"123 Main Street, Kingwood, TX 77345"`. Only the street shows. |
| `subdivision` | Shown under the street |
| `off_market_date` | `"2026-03-14"` |
| `home_photos` | 4 to 6 photos, front of the house first. Extras are skipped if there isn't time for them. |
| `neighborhood_stats` | 1 or 2. Each has a short `value` and a `label`. In a label, `{month}` becomes "March", `{month_year}` becomes "March 2026", and `{subdivision}` fills in the name. |
| `diane_clip` | `"clips/diane.mp4"` |
| `output_path` | `"output/123-main.mp4"` |
| `face_center` | Optional. Where your face is in the recording, across then down, from 0 to 1. The default is `[0.5, 0.36]`. Change it if the bubble cuts you off. |

Paths start from this folder. Listing photos usually belong to the photographer or the listing brokerage, so check that you have permission to use them.

## Fixing caption timing

Each render saves its caption timing beside the video, for example `output/123-main.captions.srt`. To adjust it, copy that file to `clips/diane.srt` and edit it. The `.srt` is used instead of the `.txt`.

## File size

Videos stay under 14.5 MB, which suits iMessage. Android and green-bubble texts often have a much lower limit, so make a smaller copy for those:

```
python3 render.py properties/123-main.json --max-mb 3
```

## What it refuses to do

It stops and tells you why if it finds a missing stat or photo, a leftover blank, a long dash, "CMA", "past client", a future date, a missing marker, or a recording with no sound. It cannot tell whether a number is correct, so check those against the MLS.

## Privacy

This GitHub repository is public. Everything in `properties/`, `output/` and your recordings in `clips/` is set to stay out of it. Keep homeowner photos in `properties/`, and keep your own backup.

## Files

`render.py` does the work. `tools/make_music.py` rebuilds the quiet music track, which was generated for this project and needs no license. The font is Inter (open license, in `assets/fonts`).

# Native PowerPoint narration and animation

Run [compose.ps1](../scripts/compose.ps1) on Windows with PowerShell and desktop PowerPoint. Use a trusted, static, layered PPTX. Resolve hidden slides, existing animations and media on a separate working copy or use an exporter that preserves them. The script leaves the source untouched and refuses an existing output directory. Keep narration files in the working project.

## Inspect the page objects

From the DesignX root, run the following in PowerShell.

```powershell
$renderer = '.\code2video\scripts\compose.ps1'
& $renderer -Deck '.\work\layered.pptx' -Inspect
$voice = New-Object -ComObject SAPI.SpVoice
$voice.GetVoices() | ForEach-Object { $_.GetDescription() }
```

The inspection returns slide dimensions and top-level objects with slide-local IDs, names, text excerpts and bounding boxes in points (left, top, width, height). Match each ID to a visible object. Group related pieces before inspection and refresh the ID list after any grouping or replacement. Leave the background out of the effect list. Check if a single full-page picture hides the other objects.

## Write the cue plan

For existing narration, match the recording to the visible slide content. If one track spans the deck, listen or transcribe locally, mark the page boundaries, then split a working copy at those pauses with a trusted audio editor or FFmpeg. Preserve all words and keep the original recording. One clip per slide can drive several effects using their offsets within that clip. Put the spoken transcript in `text`. When pauses are already in the files, set `lead`, `pause` and `tail` to zero as appropriate. For an exact runtime, budget for frame rounding and verify the final file.

Save UTF-8 JSON with one entry for every slide, starting at 1. Use actual shape IDs and spoken lines. This two-slide example assumes ID 3 and ID 5 are separate foreground objects on the first page and ID 3 is a label on the second.

```json
{
  "slides": [
    {
      "slide": 1,
      "lead": 0.25,
      "cues": [
        {
          "text": "How do you tell these two cats apart?",
          "audio": "audio/01-a.wav",
          "effects": [
            {"id": 3, "kind": "fade", "offset": -0.1, "duration": 0.35},
            {"id": 5, "kind": "wipe", "offset": 0.55, "duration": 0.4}
          ],
          "pause": 0.2
        },
        {
          "text": "Look at the tips of their ears.",
          "audio": "audio/01-b.wav"
        }
      ]
    },
    {
      "slide": 2,
      "cues": [
        {
          "text": "This Maine Coon has tufts that extend past the ear tips.",
          "audio": "audio/02-a.wav",
          "effects": [{"id": 3, "kind": "softzoom"}]
        }
      ],
      "tail": 0.6
    }
  ]
}
```

- Each cue needs `text`. Give it a PowerPoint-compatible recording in `audio`, preferably PCM WAV. Relative paths resolve from the JSON file. To synthesize a cue locally, omit its `audio` and pass the exact installed voice name as `-Voice`. Use a voice suited to the language. The script never uploads audio or contacts a speech provider.
- All times are seconds. `lead` defaults to 0.25, the inter-cue `pause` to 0.16 and `tail` to 0.45. PowerPoint measures every recording. Account for silence already in the clips. A short negative `offset` anticipates the cue, clamped to the slide start. The last event or recording to finish determines when the tail begins.
- Choose one entrance per animated shape from `appear`, `fade`, `wipe`, `zoom`, `softzoom` or `fly`. Use `teeter` sparingly for emphasis on an already visible shape. The default effect duration is 0.4 seconds. Appear is instantaneous. Keep the main subjects visible long enough to read.

## Render and check

```powershell
& $renderer -Deck '.\work\layered.pptx' -Plan '.\work\cues.json' -OutDir '.\work\render-01' -Height 1080 -Fps 30
```

For locally synthesized cues add `-Voice` followed by the exact installed name. The default export timeout is 1,800 seconds. Increase `-TimeoutSeconds` for a long deck. The source page aspect ratio determines the width. Check the encoder's actual dimensions, particularly for portrait pages.

The output directory contains `animated.pptx`, `video.mp4`, `timing.json` and any synthesized WAV files. The JSON records planned slide starts and durations plus slide-relative speech intervals. Add each slide's start to its cue times for global timestamps. Inspect the actual exported movie before reusing those timestamps for captions. PowerPoint can round near frame boundaries.

When available, use FFprobe to inspect the movie and listen to the narration in a player.

```powershell
ffprobe -v error -show_entries stream=codec_type,codec_name,width,height,avg_frame_rate,duration:format=duration -of json '.\work\render-01\video.mp4'
```

If the recorded voice drifts, compare the first cue of each slide against the measured audio. Adjust the slide's `lead`, the preceding cue's `pause`, or excess silence in a working clip. For a visual that enters too early or too late, adjust that effect's `offset`. Re-export from the static source into a new directory. Reuse the earlier WAV files through `audio` to avoid recording unchanged lines again.

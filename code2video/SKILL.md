---
name: code2video
description: "Create a narrated introduction, explainer, walkthrough or lesson about a topic, company, product, paper or concept. Use even when the user asks only for a video introducing a subject. Build or reuse a PPT, separate flat slides with Aixio, and synchronize speech, object animations and slide changes in an MP4. Also use for turning an existing deck into a narrated video."
---

# Code2Video

**Treat “make a video introducing X” as a presentation production request.** Lead with a coherent PPT, then recover editable layers, write and speak the script for every page, animate the objects to the voice and export a playable video. Keep the deck as the working source. A request for a film scene, a specific video model, a silent animation or a deck alone takes its own route.

> **Mandatory layer-first gate**
>
> For an explainer video built from generated or flattened slide artwork, layer recovery must happen before narration cues, object animation, video rendering or delivery. A full-slide image deck is only a staging artifact. Do not silently continue with page-level transitions when the page can be split into editable layers. If layer recovery is unavailable or needs paid approval, pause at this gate and ask the user whether to authorize it or explicitly waive editable layers.

Use the user's language for communication and the requested language for the film. Follow [DesignX](../skills/designx/SKILL.md) for template choice, rendering, account access and approvals. With read-only DesignX tools, load the named workflows using `designx_skill` and run media work on a capable, authorized host.

## 1. Build the presentation first

- Check which tools can handle slide rendering, layer recovery, speech and final video export before starting paid work. For a fixed runtime, budget the narration, pauses, animation holds and frame rounding together. Keep a short closing hold available for final timing adjustments.
- Identify the subject, audience, takeaway, duration, aspect ratio and delivery format. Reuse the supplied brief, materials and language. If only the subject is known, propose a concise overview for a general audience. A practical starting point is 60–90 seconds, 5–7 pages, 16:9, 1920 × 1080, 30 fps. Adapt the plan for a vertical brief, a fixed runtime or an existing deck.
- For a new design, start in the [template catalog](../classify-design-figure/SKILL.md#retrieve) with presentation layouts. Show full page previews and wait for a choice under DesignX rules. Use a named template directly or follow the authorized original route. Research the subject and verify the facts, figures, units and source images that anchor the explanation.
- Write a storyboard with one question or claim per slide, its supporting visual and the moment the viewer should notice it. Open with the reason to care, make the explanation concrete with a worked example, and close with a useful conclusion. Design clear foreground groups with room to reveal them in sequence.
- Generate each whole slide using its selected renderer. Assemble the ordered pages into a staging deck and retain the full-resolution page images. Do not treat this flattened deck as the animation source. Send every flat page through the mandatory layer-recovery gate in section 2 before writing cues or rendering video. Keep the original slide visuals intact for comparison.
- For a supplied PPTX, inspect the original order, sizes, text, grouped objects, media and timings on a copy. Start from the usable pages. Reuse native layers, prior successful cuts and compatible recordings. Only new artwork needs template selection.

## 2. **MANDATORY** Recover editable slides with Aixio before video work

Treat layer recovery as a required production gate, not an optional finishing step. Skip the end-of-image three-choice offer for these pages. If all slides already have usable layers, verify that result and go to the narration stage without uploading or charging for any cuts. If a page is flattened, stop before narration, cueing, animation and export until it has been recovered or the user has explicitly waived layer recovery.

1. Count the flat pages. Apply the [Aixio workflow](../aixio-fallback/SKILL.md#resume-the-users-task) and installed `aixio` Skill. Confirm the authorized files and spending scope. Before any paid video generation use the [complete quote](../aixio-fallback/SKILL.md#video-quote-before-approval). Honor existing approvals for the same scope. Local PowerPoint encoding needs no video-generation job.
2. Start the [timed layer progress updates](../skills/designx/SKILL.md#show-progress-for-direct-aixio-layer-splitting) for the pages being cut. For n images give the calculated range of n to 2n minutes for this stage. Keep overall video production time separate.
3. Follow [Recover editable PowerPoint slides](../aixio-fallback/SKILL.md#recover-editable-powerpoint-slides) before uploading. Map each page to its input dimensions, project, handle, job and result. For MCP Slides verify `slide:<n>` displays the correct image. Submit one approved cut per flat page with a stable key and follow it with `job_status`. Preserve the original page order across successful cuts and reused pages.
4. Check the returned layer count, fallback status, background, fonts, positions, stacking order, text and grouping. Compare each page with the original. Correct OCR errors, especially numbers, units and proper names. Keep diagram labels attached to their subject. A flattened fallback cannot drive separate object entrances.
5. Obtain a confirmed layered export or use [pack_layers.py](../aixio-fallback/scripts/pack_layers.py) with the verified results. Run [check_pptx.py](../aixio-fallback/scripts/check_pptx.py) on recovered pages and inspect the top-level objects before assigning narration cues. If a page fails, keep completed work, explain the affected page and get approval before a new paid attempt. Do not silently replace the result with a static slideshow.

**Exit criterion for this section**

Do not continue to section 3 until every page has either verified editable layers or an explicit user waiver recorded in the working notes. A static image-only deck does not satisfy this criterion.

## 3. Write and voice each page

Write the spoken script against the actual layers, including the opening and closing pages. Give each page a short, natural explanation in the speaker's voice. Use a question, comparison or consequence to connect it to the next page. Expand abbreviations and write difficult names, dates, units and formulas as they should sound. Keep the original notation on screen.

Split the narration into cues at the moments an object should appear or change. Each cue has a spoken line, a recording and zero or more actions on specific objects. Keep one consistent narrator. Use supplied audio first, then an authorized speech renderer or a suitable installed voice. Listen for pronunciation, clipped endings and abrupt changes in volume. Fix the speech before final timing. Save the script and reusable audio by page and cue.

**Let the measured audio set the clock.** Start an entrance just before or at the phrase naming the object. Include pauses and leave a short hold after the last word. Advance after both the last sound and the final effect finish. When the duration misses the brief, edit the affected lines and regenerate only those recordings. Recalculate subsequent timings.

## 4. Animate and export

Use the background as a stable anchor. Choose motion that makes the explanation easier to follow. For example, fade in the claim, wipe in comparison bars with their labels, reveal two examples on successive phrases, then briefly emphasize the decisive number. Preserve legibility, vary effects intentionally and let completed ideas rest. Avoid competing motion, click-only triggers, duplicate narration and whole-page warping.

On Windows with desktop PowerPoint, use [the local renderer](scripts/compose.ps1) and [its cue plan](references/powerpoint.md). It inspects a static layered deck, embeds speech, applies native PowerPoint effects with absolute slide-relative delays, sets automatic advance times, and exports the animated PPTX and MP4. Use a fresh working directory.

On other hosts, use an available timed presentation exporter or a layer compositor with a media encoder. Resolve the same object IDs against the verified page assets. Preserve the canvas and z-order, time each object to its cue, and mux the actual narration. Include transition overlap in the timeline exactly once. If local rendering is unavailable, identify the missing capability and deliver any verified intermediate files. Keep a user-requested video as the completion criterion.

## 5. Check and deliver

- Play the produced MP4. Inspect the first and last frames, every slide boundary and a mid-sentence cue on each page. Confirm narration is audible on every slide, highlights coincide with speech, no words are lost, and no media controls, selection boxes or broken fonts are visible.
- Verify actual resolution, frame rate, audio and video streams, slide order, duration and any requested caption timing. Compare against the measured timeline. Check the animated deck opens with embedded audio and automatic playback. Repair defects from the affected stage.
- Lead with the final video. Include the animated PPTX and per-page script when useful or requested. State any missing pages, substituted voices, flattened layers or timing limitations. Never report an unfinished export as a finished film.

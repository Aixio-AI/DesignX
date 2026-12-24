# Render an existing, layered PowerPoint deck. All media and motion stay in a new copy.
[CmdletBinding(DefaultParameterSetName='Render')]
param(
    [Parameter(Mandatory)][string]$Deck,
    [Parameter(Mandatory,ParameterSetName='Inspect')][switch]$Inspect,
    [Parameter(Mandatory,ParameterSetName='Render')][string]$Plan,
    [Parameter(Mandatory,ParameterSetName='Render')][string]$OutDir,
    [string]$Voice,
    [ValidateRange(240,2160)][int]$Height = 1080,
    [ValidateRange(1,60)][int]$Fps = 30,
    [ValidateRange(30,86400)][int]$TimeoutSeconds = 1800
)
$ErrorActionPreference = 'Stop'
$effects = @{ appear=1; fly=2; fade=10; wipe=22; zoom=23; softzoom=48; teeter=80 }
function Get-Seconds($Value, [double]$Default, [double]$Minimum, [double]$Maximum) {
    if ($null -eq $Value) { return $Default }
    $n = [double]$Value
    if ([double]::IsNaN($n) -or $n -lt $Minimum -or $n -gt $Maximum) {
        throw "Timing $Value outside $Minimum..$Maximum seconds."
    }
    return $n
}
function Write-SpeechClip([string]$Text, [string]$File, $Speaker) {
    if (!$Speaker) { throw 'Supply a local audio clip for each cue or select an installed -Voice.' }
    $stream = New-Object -ComObject SAPI.SpFileStream
    try {
        $stream.Format.Type = 22  # PCM 22.05 kHz, 16-bit, mono
        $stream.Open($File, 3, $false)
        $Speaker.AudioOutputStream = $stream
        [void]$Speaker.Speak($Text, 16)  # Plain text, no XML interpretation
    } finally { $stream.Close() }
}
$source = (Get-Item -LiteralPath $Deck).FullName
if ([IO.Path]::GetExtension($source) -ne '.pptx') { throw 'Use a local .pptx file.' }
if (!$Inspect) {
    $planPath = (Get-Item -LiteralPath $Plan).FullName
    $spec = Get-Content -LiteralPath $planPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if (!$spec.slides) { throw 'Plan must contain slides.' }
    $root = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutDir)
    if (Test-Path -LiteralPath $root) { throw 'Use a new output directory. Existing files will not be overwritten.' }
}
$ppt = New-Object -ComObject PowerPoint.Application
$presentation = $null
$speaker = $null
try {
    # ReadOnly, Untitled, WithWindow. Never quit PowerPoint or touch another deck.
    $presentation = $ppt.Presentations.Open($source, -1, -1, 0)
    if ($Inspect) {
        $pages = foreach ($s in $presentation.Slides) {
            $objects = foreach ($shape in $s.Shapes) {
                $snippet = ''
                if ($shape.HasTextFrame -eq -1) { $snippet = [string]$shape.TextFrame.TextRange.Text }
                [ordered]@{
                    id=$shape.Id; name=$shape.Name; type=$shape.Type
                    box=@($shape.Left,$shape.Top,$shape.Width,$shape.Height)
                    text=$snippet.Substring(0,[Math]::Min(75,$snippet.Length))
                }
            }
            [ordered]@{
                slide=$s.SlideIndex; hidden=[bool]$s.SlideShowTransition.Hidden
                animations=$s.TimeLine.MainSequence.Count; interactive=$s.TimeLine.InteractiveSequences.Count
                media=@($objects | Where-Object { $_.type -eq 16 }).Count; objects=@($objects)
            }
        }
        [ordered]@{width=$presentation.PageSetup.SlideWidth; height=$presentation.PageSetup.SlideHeight; slides=@($pages)} | ConvertTo-Json -Depth 6
        return
    }
    if ($presentation.Slides.Count -ne $spec.slides.Count) { throw 'Plan and deck slide counts differ.' }
    if ($Voice) {
        $speaker = New-Object -ComObject SAPI.SpVoice
        $voices = @($speaker.GetVoices() | Where-Object { $_.GetDescription() -eq $Voice })
        if ($voices.Count -ne 1) { throw "No unique installed voice named $Voice." }
        $speaker.Voice = $voices[0]
    }
    [void][IO.Directory]::CreateDirectory($root)
    $timeline = @()
    $elapsed = 0.0
    foreach ($slide in $presentation.Slides) {
        $n = $slide.SlideIndex
        $page = $spec.slides[$n-1]
        if ($page.slide -ne $n -or !$page.cues) { throw "Missing or out-of-order narration on slide $n." }
        $seq = $slide.TimeLine.MainSequence
        if ($slide.SlideShowTransition.Hidden -or $seq.Count -or $slide.TimeLine.InteractiveSequences.Count) {
            throw "Slide $n is hidden or already animated. Prepare a static, visible working copy."
        }
        $objects = @{}
        foreach ($shape in $slide.Shapes) {
            if ($shape.Type -eq 16) { throw "Existing media on slide $n. Resolve it on a working copy first." }
            $objects[[int]$shape.Id] = $shape
        }
        $clock = Get-Seconds $page.lead 0.25 0 60
        $end = 0.0
        $events = @()
        $lines = @()
        $entered = @{}
        $i = 0
        foreach ($cue in $page.cues) {
            $i++
            $line = ([string]$cue.text).Trim()
            if (!$line) { throw "Missing speech on slide $n, cue $i." }
            if ($cue.audio) {
                $audio = [string]$cue.audio
                if (![IO.Path]::IsPathRooted($audio)) { $audio = Join-Path (Split-Path $planPath) $audio }
                $audio = (Get-Item -LiteralPath $audio).FullName
            } else {
                $audio = Join-Path $root ("voice-{0:D3}-{1:D3}.wav" -f $n,$i)
                Write-SpeechClip $line $audio $speaker
            }
            # Negative insertion coordinates can make Office center the speaker icon.
            $outside = [single]($presentation.PageSetup.SlideWidth + 24)
            $media = $slide.Shapes.AddMediaObject2($audio, 0, -1, $outside, 10, 12, 12)
            $media.Left = $outside
            $media.Name = "Narration-$n-$i"
            $seconds = $media.MediaFormat.Length / 1000.0
            if ($seconds -le 0) { throw "PowerPoint could not measure $audio." }
            $events += @{ at=$clock; target=$media; type=83; duration=0; priority=0 }
            $lines += [ordered]@{text=$line; start=$clock; end=($clock+$seconds)}
            foreach ($fx in $cue.effects) {
                $id = [int]$fx.id
                $kind = [string]$fx.kind
                if (!$objects.ContainsKey($id) -or !$effects.ContainsKey($kind)) {
                    throw "Unknown shape $id or effect '$kind' on slide $n."
                }
                if ($kind -ne 'teeter') {
                    if ($entered.ContainsKey($id)) { throw "Duplicate entrance for shape $id on slide $n." }
                    $entered[$id] = $true
                }
                $at = [Math]::Max(0.0, $clock + (Get-Seconds $fx.offset 0 -60 60))
                $duration = Get-Seconds $fx.duration 0.4 0.05 10
                $events += @{ at=$at; target=$objects[$id]; type=$effects[$kind]; duration=$duration; priority=1 }
                $end = [Math]::Max($end, $at + $duration)
            }
            $clock += $seconds
            if ($i -lt $page.cues.Count) { $clock += Get-Seconds $cue.pause 0.16 0 60 }
        }
        # Only newly inserted media can have auto-created triggers on this static slide.
        while ($seq.Count -gt 0) { $seq.Item(1).Delete() }
        # One automatic group per slide. All delays use the same slide-start origin.
        foreach ($e in ($events | Sort-Object { $_.at }, { $_.priority })) {
            $effect = $seq.AddEffect($e.target, $e.type, 0, 2)
            $effect.Timing.TriggerDelayTime = [single]$e.at
            if ($e.duration -gt 0 -and $e.type -ne 1) { $effect.Timing.Duration = [single]$e.duration }
        }
        $length = [Math]::Ceiling(([Math]::Max($clock,$end) + (Get-Seconds $page.tail 0.45 0 60))*$Fps)/$Fps
        $transition = $slide.SlideShowTransition
        $transition.EntryEffect = 0
        $transition.AdvanceOnClick = 0
        $transition.AdvanceOnTime = -1
        $transition.AdvanceTime = [single]$length
        $timeline += [ordered]@{slide=$n; start=$elapsed; duration=$length; cues=$lines}
        $elapsed += $length
    }
    $presentation.SlideShowSettings.AdvanceMode = 2
    $presentation.SlideShowSettings.ShowWithAnimation = -1
    $presentation.SlideShowSettings.ShowWithNarration = -1
    $movie = Join-Path $root 'video.mp4'
    ConvertTo-Json -InputObject $timeline -Depth 6 | Set-Content -Encoding utf8 -LiteralPath (Join-Path $root 'timing.json')
    $presentation.SaveAs((Join-Path $root 'animated.pptx'), 24)
    $presentation.CreateVideo($movie, $true, 5, $Height, $Fps, 90)
    $timer = [Diagnostics.Stopwatch]::StartNew()
    do {
        Start-Sleep -Milliseconds 700
        $state = $presentation.CreateVideoStatus
        if ($state -eq 4) { throw 'PowerPoint video export failed.' }
        if ($timer.Elapsed.TotalSeconds -gt $TimeoutSeconds) { throw 'Video export timed out. Check the working copy.' }
    } while ($state -ne 3)
    if ((Get-Item -LiteralPath $movie).Length -eq 0) { throw 'Empty video export.' }
    [ordered]@{file=$movie; slides=$timeline.Count; planned_seconds=$elapsed} | ConvertTo-Json
} finally {
    if ($null -ne $presentation) {
        $presentation.Saved = -1
        $presentation.Close()
    }
    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($ppt)
}

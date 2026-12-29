# Limited animation pilot

**English** · [Português do Brasil](piloto.md) · [Home](../README.md)

The [pilot for issue #7](https://github.com/munifgebara/mme/issues/7) covered an 18-minute, 48-second episode. The [public sample](amostra.mp4) runs from approximately 00:08 to 00:23. The opening was created in C# before development of the Python engine.

## Production and measurements

The seven illustrations and synchronized narration were ready before the test. Preparing the script and the first shots took about ten minutes during development, including engine programming. This estimate excludes prior asset production and subsequent revisions.

The first full render took 37.8 seconds with four parallel workers and libx264. It reused the pre-rendered opening and incurred no additional video or voice API charges.

| Final edit | Value |
| --- | --- |
| Shots | 163 |
| Frames | 13,536 at 12 fps |
| Video | 1280 × 720 |
| Audio | AAC |
| Selectable subtitles | 366 cues |
| Navigation markers | 10 |

The director chose the cuts, framing, panel crops, facial landmarks and dialogue exceptions. The mouth has three poses, resting, partly open and open. A blink temporarily replaces the original eyes.

Reviewers sampled off-screen dialogue, on-screen speech, a close-up of the sensor, split panels, scene changes and the ending. Long balloons were split at word timestamps to keep faces visible. The entire MP4 decoded without errors.

## Reusing the dialogue controls

The pilot measured audio energy in windows of one video frame. For each visible character, pass the character name, active speaker and mono PCM16 samples to `mme.poses.mouth_pose`. A return value of `None` keeps the original drawing. Otherwise pass the returned pose and mouth coordinates to `draw_pose`. The `override` parameter accepts `closed`, `mid` and `open`. Use `thought=True` for internal dialogue.

`SpeechTest.test_dialogue` switches between two speakers and includes an off-screen voice, a pause, a thought and manual overrides. The engine selects poses by audio energy without identifying phonemes.

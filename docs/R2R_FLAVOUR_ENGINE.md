# R2R // SynthLab — flavour engine (alpha)

The agent translates the producer's language into genre, musical role, tempo,
energy, intended arrangement section, timbral family and spatial intent.
Use find_reference_presets and describe_preset on legitimate locally installed
references before creative generation. Do not copy commercial banks or use
past AI-generated presets as the sole benchmark.

## Workflow
1. Resolve context: lead vs counter-lead, main acid vs background acid,
   bass register, kick/sub space, breakdown vs drop, and wet/dry balance.
2. Choose a coherent flavour and role counts. Call generate_flavour_bank with
   dry_run=true; inspect each spec. The deterministic engine offers a starting
   point, not audio-derived semantic inference. For finer free-text intent,
   edit the returned specs with the original generate_preset tool.
3. Diversify waveform, articulation, rhythmic motif and FX topology;
   do not merely change cutoff and reverb. Use the same macro semantics
   where meaningful. Keep bass dry and gates upstream of time effects.
4. Write to a new folder using dry_run=false only when ready. Review failures.
5. Load a small subset in real Serum first. Test held notes/chords, MIDI,
   macro extremes, mono, kick/bass context, gain, tails and transients.
   Do not claim release-ready quality without actual rendering and listening.

Example MCP arguments: {"flavour":"uplifting","roles":{"acid":16,"gate":16,"bass":8,"lead":8,"pluck":8,"pad":4},"bpm":140,"seed":42,"dry_run":true}

## Implemented
Four profile priors: uplifting, tech_trance, acid_techno, melodic_techno.
Seven roles, seeded palette and rhythmic variations, custom LFO curves,
three acid arpeggiator motifs plus external-MIDI acid variants, four mapped
macros, serial distortion/modulation/EQ/compression/delay/reverb as appropriate.
Maximum 200 presets per request; output uses existing native writer.

## Limits / next work
- Current gate shapes are quarter-note synchronized with four subdivisions,
  not unique full-bar curves. Acid arpeggiator note attributes do not expose
  true per-step accents; velocity-to-filter is available for external MIDI.
  Slide behavior must be checked live.
- Delay is literal seconds at target BPM, with right delay capped at 320ms
  by upstream bounds; not dynamically synced to the DAW.
- Reverb size is a percentage, not calibrated decay seconds.
- No measured reference audio, render loop, audio-based duplicate detection,
  external DAW FX, or persistent producer-feedback learning in this version.
- Internal FX parameters use upstream schema; verify native output in Serum
  before release. Do not infer that structural validation is listening QA.
- Future: profile constraints and reference embeddings, actual rendering,
  macro extremes, full-bar sync, MIDI exports, loudness/headroom, stereo
  low-end and wet-tail checks, and automated diversity scoring.

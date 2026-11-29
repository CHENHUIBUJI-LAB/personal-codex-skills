# Identifying the requested choral voice

Use this evidence in descending order of reliability. Record which evidence applies.

1. Explicit part or staff label: `Soprano`/`S`, `Alto`/`A`, `Tenor`/`T`, `Bass`/`B`, named subparts such as `S1`/`S2`, `Baritone`, or an unambiguous localized equivalent matching the user's request.
2. Bracket/brace hierarchy: locate the vocal choir group first, then the requested voice within it.
3. Lyrics and vocal engraving: a vocal staff normally aligns with the choir's sung text and phrasing; use lyrics only to identify the staff, never to derive notes or rhythm.
4. SATB order: Soprano, Alto, Tenor, Bass is common, but only supporting evidence. Instrumental staves may appear above, between, or below the choir.
5. Register and clef: use them only as supporting evidence. Soprano and alto may both use treble clef; tenor may use octave treble or bass clef; historical clefs, octave signs and atypical layouts exist.

## Shared vocal staves

- Find explicit `S/A`, `T/B`, voice numbers, lyrics alignment, or stem conventions.
- Upper voices commonly use up-stems and lower voices down-stems, but verify each score's conventions against labels and several measures.
- At unisons, retain the note even if only one notehead is printed.
- Preserve the requested identity through voice crossings; do not choose or reorder branches solely by pitch height.
- If assignment remains ambiguous, cite the exact page/system/measure and ask for confirmation or create clearly labeled candidates.

## Divisi in any requested part

- Preserve the score's branch names and identities, for example S1/S2, A1/A2, T1/T2 or B1/B2.
- `unis.` ends the divisi; `div.` or separate stems begins it.
- Follow the user's combined/separate choice first. Otherwise use one harmony file for sparse brief shared-rhythm splits, and separate complete versions for substantially different lines or independent rhythms. Record the reason; each delivered version gets original/slow WAV plus MIDI. An explicit request for one subpart narrows the selected line.
- In separate versions copy common unison events into both; in combined harmony sound each shared unison strike once. Retain rests affecting only one branch and both pitches at a split.
- In JSON set `part` and `branch_names`, and keep the `notes` array in that source-defined branch order even when voices cross. For different rhythms, subdivide a shared event grid and tie sustained notes as needed, or use an engine supporting independent voices.

## Excluding accompaniment

Do not select a piano grand staff, organ, continuo, cello, double bass, or orchestral reduction merely because it is the lowest staff. Check for instrumental labels, braces, absence of aligned choir lyrics, multiple simultaneous notes, and accompaniment figures.

## Page and system continuity

On every new page or changed layout, verify the label/bracket and trace the staff from the preceding system. Watch for omitted empty staves, condensed vocal systems, cue-sized notes, ossias, and rehearsal piano reductions.

## Pitch conventions

- Read the active clef on each system; do not assume it continues if a clef change is printed.
- A tenor treble clef with an 8 below sounds an octave lower, but do not apply that convention to a bass-clef staff.
- Respect written key signatures and local accidentals. If the source is a transposed instrumental rehearsal part rather than a concert-pitch vocal score, disclose and resolve the transposition before rendering.

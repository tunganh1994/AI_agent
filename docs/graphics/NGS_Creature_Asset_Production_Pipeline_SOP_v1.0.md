# NGS Creature Asset Production Pipeline

## Standard Operating Procedure (SOP) v1.0

-   **Project:** MONSTERBOUND
-   **System:** Nexus Game Studio (NGS)
-   **Execution agent:** Antigravity (ATG)
-   **Review:** GPT + human approval
-   **Target engine:** Godot 4.x
-   **Baseline:** POC-001 Charizard
-   **Last updated:** 2026-12-31

## 1. Purpose

This SOP standardizes the complete workflow for producing a creature
game asset, from concept generation to animation, QA, Godot integration,
runtime validation, and final packaging.

The goal is to reuse one documented process for future creatures instead
of writing separate prompts for every production step. ATG must execute
the workflow, reuse existing NGS tools, and deliver reviewable evidence.
This document does not imply that an unavailable provider or untested
capability is implemented.

## 2. Scope

The workflow includes:

1.  Preparation and reference validation.
2.  Concept and source image generation.
3.  Alpha extraction and cleanup.
4.  Animation specification and production.
5.  Animation QA and correction.
6.  Atlas packing and Godot integration.
7.  Runtime and gameplay validation.
8.  Final packaging, registry update, and version control.

The default animation set is conditional on anatomy and gameplay:

-   `idle`
-   movement-specific animation such as `run`, `swim`, `fly`, or
    `wing_flap`
-   `attack`
-   `hit`
-   `ko`

Do not force an irrelevant animation onto a creature. Add other
animations when the game design requires them.

## 3. Roles

  -----------------------------------------------------------------------
  Role                                Responsibility
  ----------------------------------- -----------------------------------
  Antigravity / execution agent       Inspect, generate, process,
                                      animate, integrate, test, fix,
                                      collect evidence, and report

  GPT reviewer                        Review supplied images, animation
                                      previews, architecture, test
                                      evidence, and limitations

  Human owner                         Choose creative direction, approve
                                      significant changes, and give final
                                      asset approval
  -----------------------------------------------------------------------

ATG should autonomously perform routine, reversible work. It must
request approval before destructive operations, overwriting approved
assets, changing project-wide conventions, or materially expanding
scope.

## 4. Mandatory project rules

Before production, ATG MUST:

1.  Read `docs/art/MONSTERBOUND_VISUAL_STYLE_GUIDE.md`.
2.  Inspect registered `environment_master` and `character_master`.
3.  Read relevant creature and character asset registries.
4.  Inspect existing Graphics Agent architecture, pipeline
    specifications, QA specifications, and reusable tools.
5.  Check the current Git branch and working tree.
6.  Identify engine version, available providers/models, disk space, and
    hardware constraints.

Constraints:

-   Maintain MONSTERBOUND's established visual style.
-   Use stable Creature IDs and English asset naming.
-   Preserve source images and approved versions.
-   Never overwrite or delete approved assets without explicit approval.
-   Isolate outputs in the creature's own workspace.
-   Record SHA-256 for canonical source and final assets.
-   Reuse existing NGS tools; avoid duplicate implementations.
-   Never fabricate capabilities, test results, or benchmark figures.
-   Do not merge into `develop` or `main` unless explicitly instructed.
-   Commit only to the designated working branch.
-   Report blockers precisely and continue independent safe work where
    possible.

## 5. Standard directory structure

Follow existing repository conventions if an equivalent structure
already exists. Otherwise use:

``` text
CREATURE-XXX_NAME/
├── brief/
│   ├── creature_brief.json
│   └── animation_spec.json
├── source/
│   ├── concept_original.png
│   └── source_metadata.json
├── processing/
│   ├── alpha/
│   ├── masks/
│   └── qa/
├── animations/
│   ├── idle/
│   ├── movement/
│   ├── attack/
│   ├── hit/
│   └── ko/
├── integration/
│   ├── atlas/
│   ├── metadata/
│   └── godot/
├── tests/
│   ├── scenes/
│   ├── scripts/
│   ├── screenshots/
│   ├── gifs/
│   └── telemetry/
├── reports/
└── manifest.json
```

Each applicable animation folder should contain source frames, final
spritesheet, contact sheet, GIF preview, metadata, and QA evidence. Keep
source, intermediate, candidate, rejected, and approved versions
distinguishable.

## 6. End-to-end production workflow

### Phase 0 --- Preparation and reference gate

**Objective:** Establish creature identity, requirements, workspace, and
visual constraints.

Tasks:

1.  Read all mandatory references and documents in Section 4.
2.  Create `creature_brief.json` containing:
    -   Creature ID and English name;
    -   type/element and gameplay role, if defined;
    -   silhouette and anatomy;
    -   primary and secondary colors;
    -   distinctive features;
    -   view, framing, and reference image paths;
    -   applicable animation list.
3.  Create `animation_spec.json` containing:
    -   animation name and gameplay purpose;
    -   frame count and FPS target;
    -   duration and loop policy;
    -   key poses and motion phases;
    -   pivot and ground-contact requirements;
    -   event frames where relevant.
4.  Check tools, providers, models, disk space, and VRAM.
5.  Create a dedicated workspace and initial manifest.

**Deliverables:** creature brief, animation specification, manifest,
reference-validation report.

**Gate:** Do not generate until references and asset identity are
established.

### Phase 1 --- Concept and source generation

**Objective:** Produce a source image that meets the brief and visual
style.

Tasks:

1.  Prefer configured local ComfyUI when suitable and available.
2.  Verify ComfyUI, checkpoint, workflow, and hardware headroom.
3.  Generate concept candidates.
4.  Evaluate silhouette, anatomy, proportions, palette, face,
    distinctive features, and style consistency.
5.  Select a candidate and preserve the original source unchanged.
6.  Record prompt, seed, checkpoint, workflow, dimensions, provider, and
    settings where available.

If identity or anatomy is wrong, revise the generation input; do not
silently substitute an unrelated design.

**Deliverables:** source PNG, candidate contact sheet when applicable,
workflow/configuration, generation metadata and report.

### Phase 2 --- Alpha processing and cleanup

**Objective:** Produce a clean transparent master suitable for
animation.

Tasks:

1.  Extract or generate RGBA transparency.
2.  Detect background-connected regions and enclosed background pockets.
3.  Remove background residue, halos, stray pixels, and unintended gaps.
4.  Preserve legitimate light-colored details such as eyes, teeth,
    claws, and belly markings.
5.  Normalize fully transparent pixels where appropriate.
6.  Inspect checkerboard, light, dark, and representative game
    backgrounds.
7.  Compare processed output with the source and record hashes.

Do not blanket-remove white pixels when the creature itself contains
white or cream regions. Use masks, connected-component analysis, and
localized inspection.

**Deliverables:** clean master RGBA PNG, alpha diagnostics,
checkerboard/light/dark QA images, processing configuration,
before/after report, SHA-256.

### Phase 3 --- Animation specification and production

**Objective:** Produce the applicable animation set while preserving
identity and anatomy.

For each animation:

1.  Define gameplay purpose and state transition.
2.  Define frame count, FPS, duration, loop policy, key poses, and event
    frames.
3.  Define stable pivots, ground contact, and anchor points.
4.  Generate or derive frames using available workflows.
5.  Preserve silhouette, palette, proportions, and recognizable
    features.
6.  Export individual RGBA frames and spritesheet.
7.  Generate contact sheet and GIF preview.
8.  Record frame order and metadata.

Recommended semantics:

  -----------------------------------------------------------------------
  Animation               Typical policy          Main requirements
  ----------------------- ----------------------- -----------------------
  Idle                    Loop                    Stable silhouette,
                                                  subtle motion, seamless
                                                  loop

  Movement                Usually loop            Ground contact or
                                                  locomotion consistency

  Attack                  Usually non-loop        Anticipation, windup,
                                                  release event, active
                                                  phase, recovery

  Hit                     Non-loop                Impact, recoil,
                                                  recovery, valid state
                                                  transition

  KO                      Non-loop with terminal  Collapse, ground
                          hold                    impact, final held pose
  -----------------------------------------------------------------------

These are defaults, not mandatory frame counts. For event-driven
animations, record the exact event frame. An interrupt before the event
must cancel it; an event already emitted must have the correct
independent lifecycle.

**Deliverables per animation:** frame PNGs or equivalent source frames,
spritesheet, contact sheet, GIF, animation metadata, production notes.

### Phase 4 --- Animation QA and correction

**Objective:** Detect and fix visual defects before integration.

Inspect:

-   frame-to-frame continuity;
-   silhouette and anatomy;
-   color drift;
-   pivot drift;
-   foot sliding and unintended ground movement;
-   alpha gaps and halos;
-   stray/disconnected pixels;
-   joint seams and layer ownership;
-   texture/frame bleeding;
-   loop continuity;
-   event-frame correctness.

Use automated checks where deterministic and visual inspection where
judgment is required.

Correction procedure:

1.  Preserve the previous version.
2.  Identify exact defect, frames, and layers.
3.  Apply the smallest safe localized patch.
4.  Regenerate affected evidence.
5.  Re-run relevant tests.
6.  Record before/after results.

Do not redesign an accepted animation curve merely to fix a small pixel
defect.

**Deliverables:** QA report, diagnostic images/zoom crops, before/after
comparison, updated spritesheet and GIF, machine-readable QA results
where practical.

### Phase 5 --- Atlas packing and Godot integration

**Objective:** Convert animation outputs into efficient, correctly
aligned game resources.

Tasks:

1.  Trim transparent bounds.
2.  Pack frames into a shared atlas when beneficial.
3.  Preserve original frame dimensions, pivot, margins, and offsets.
4.  Add gutters/padding to prevent sampling bleed.
5.  Generate atlas metadata and Godot animation resources.
6.  Configure filtering and import settings.
7.  Preserve a lossless source atlas.
8.  Prepare platform-specific compression variants.

Compression guidance:

  -----------------------------------------------------------------------
  Target                  Preferred format        Notes
  ----------------------- ----------------------- -----------------------
  Desktop                 BC7 where supported     Validate on target
                                                  renderer/GPU

  Modern Android/iOS      ASTC where supported    Validate actual device
                                                  runtime

  Android compatibility   ETC2                    Validate quality and
  fallback                                        support

  Source/archive          Lossless RGBA           Keep as canonical
                                                  source
  -----------------------------------------------------------------------

Do not assume a format is supported because the editor can encode it.
Record platform, renderer, GPU support, import mode, and fallback
behavior.

**Deliverables:** atlas PNG, atlas metadata, Godot resources, import
configuration, pivot/offset validation, compression report.

### Phase 6 --- Runtime and gameplay validation

**Objective:** Prove that the integrated asset runs correctly in Godot
and animation events behave correctly.

Create or update a reproducible test scene and scripts.

Minimum tests:

1.  Import and resource-load validation.
2.  Playback of every applicable animation.
3.  Loop and non-loop behavior.
4.  State transitions and return to Idle.
5.  Attack release event timing.
6.  Projectile lifecycle independent of later attacker animation state.
7.  Hitbox/Hurtbox collision and single-hit rules.
8.  Interrupts before and after important event frames.
9.  Multiple colliders and independent attacks in one physics tick.
10. KO transition and post-KO immunity.
11. Atlas pivot, offset, alpha edge, and texture bleed.
12. Multiple creature instances rendered simultaneously.

Measure and report:

-   engine version and renderer;
-   CPU and GPU;
-   resolution and test conditions;
-   average and observed FPS;
-   frame time;
-   draw calls;
-   texture/video memory where available;
-   errors and warnings;
-   test counts and outcomes.

Capture actual engine screenshots. Preserve raw telemetry JSON and logs.

**Online architecture constraint:** `Area2D`/`CollisionShape2D` tests
validate local prototype behavior only. They do not establish production
server authority. In online production, the server remains authoritative
for HP, damage, turn state, and battle outcomes. Client collision and
animation are presentation/input mechanisms, not the final authority.

**Deliverables:** reproducible Godot test scene, scripts, screenshots,
GIFs where useful, telemetry JSON, test log, runtime report.

### Phase 7 --- Final packaging and registry update

**Objective:** Deliver a traceable asset package ready for integration
into the game project.

Tasks:

1.  Verify expected files and resource paths.
2.  Verify animation names, frame counts, FPS, loop policies, and event
    metadata.
3.  Verify SHA-256 for canonical source and final outputs.
4.  Verify import and runtime behavior.
5.  Update the relevant Creature Asset Registry.
6.  Update manifest with version, status, and dependencies.
7.  Document known limitations and unresolved defects.
8.  Commit changes on the designated working branch.
9.  Do not merge into `develop` or `main` without explicit instruction.

**Deliverables:** final asset package, manifest, registry update, final
report, branch/commit SHA, review package.

## 7. Review Package Gate

Every phase must produce evidence reviewable without access to the local
D: drive.

Preferred delivery:

1.  Attach important PNGs directly to the conversation or publish
    accessible GitHub Raw URLs.
2.  Provide GIF previews for motion review.
3.  Provide JSON for frame specifications, QA measurements, and runtime
    telemetry.
4.  Provide Markdown reports.
5.  Include SHA-256 for canonical files.

Do not rely only on `file:///D:/...` paths; they are local to the
execution machine.

### Minimum evidence matrix

  -----------------------------------------------------------------------
  Phase                               Required evidence
  ----------------------------------- -----------------------------------
  0                                   Brief, animation spec, manifest,
                                      reference gate report

  1                                   Source PNG, candidate sheet,
                                      workflow and generation metadata

  2                                   Clean RGBA, alpha diagnostics,
                                      checkerboard/light/dark previews,
                                      hash

  3                                   Contact sheet and GIF per
                                      animation, spritesheets, metadata

  4                                   QA report, defect crops,
                                      before/after, QA data

  5                                   Atlas image, metadata, Godot
                                      resources, compression report

  6                                   Engine screenshots, test
                                      scene/scripts, telemetry JSON, logs

  7                                   Final manifest, registry entry,
                                      final report, commit SHA
  -----------------------------------------------------------------------

Create a consolidated review index linking all evidence.

## 8. Status definitions and acceptance

  -----------------------------------------------------------------------
  Status                              Meaning
  ----------------------------------- -----------------------------------
  `NOT_STARTED`                       Work has not begun

  `IN_PROGRESS`                       Work is being executed

  `PASS`                              Acceptance criteria were tested and
                                      passed

  `PASS_WITH_LIMITATIONS`             Core criteria passed with
                                      documented limitations

  `FAIL`                              A required criterion failed

  `BLOCKED`                           Work cannot proceed due to a
                                      specific blocker

  `PENDING_VISUAL_REVIEW`             Technical checks may have passed;
                                      visual review remains

  `PENDING_HUMAN_APPROVAL`            Awaiting explicit human approval

  `APPROVED`                          Explicitly approved by the
                                      authorized reviewer
  -----------------------------------------------------------------------

Do not conflate:

-   **Generated:** an output file exists.
-   **Technically validated:** automated/runtime checks passed.
-   **Visually reviewed:** image/motion quality has been inspected.
-   **Human-approved:** the owner explicitly approved it.
-   **Game-integrated:** the asset is integrated into the actual game
    project and verified in context.

An asset is not `APPROVED` merely because an agent report says tests
passed.

## 9. Final delivery report template

Every creature delivery must include:

1.  Creature ID and name.
2.  Branch and commit SHA.
3.  Source image and generation method.
4.  Visual reference/style-guide compliance.
5.  Applicable animations and specifications.
6.  Final spritesheets and atlas.
7.  Godot resources and test scene.
8.  QA outcomes and known defects.
9.  Runtime benchmark and hardware.
10. Texture memory and compression results.
11. Links to PNG, GIF, JSON, logs, and Markdown reports.
12. Status for each phase and overall status.
13. Explicit distinction between generated, technically validated,
    visually reviewed, and approved.

## 10. Reusable execution prompt

Use this prompt when starting a new creature:

> Execute the NGS Creature Asset Production Pipeline SOP v1.0 for the
> specified creature. First inspect the repository and mandatory
> references, then execute the applicable phases sequentially. Reuse
> existing NGS tools and workflows. Do not stop at planning or
> documentation: produce real images, animation previews, Godot
> resources, runtime tests, telemetry, and a complete review package. Do
> not ask for approval at every routine step. Preserve approved assets
> and request approval only for destructive or materially ambiguous
> decisions. Report blockers honestly. Do not fabricate results or mark
> unexecuted tests as PASS. Keep changes on the designated working
> branch and do not merge into develop or main. Finish with the complete
> final delivery report and accessible evidence links.

## 11. Baseline and revision policy

This SOP is based on the POC-001 Charizard workflow and its reported
validation milestones: alpha cleanup, five animation types, Godot
integration, combat lifecycle tests, atlas optimization, and
cross-platform texture-format evaluation.

Revise this SOP when:

-   a reusable tool or pipeline stage changes;
-   a new animation class becomes standard;
-   a production defect reveals a missing QA gate;
-   mobile device tests establish new platform requirements;
-   asset registry or repository conventions change.

Do not silently change this SOP during a creature task. Propose a
versioned update, document the reason, and preserve traceability.

# Validation — v0.6.5 preview

169 tests passed on Linux. The supplied blue result card passed CPU OCR at original and 2× size. A temporary SQLite run staged a draft on the first read, then kept one confirmed record, quantity one, and no pending draft on repeated reads. Windows live capture and other actual result colours remain unverified.

# Validation — v0.6.4

## v0.6.4 verification

- 162 tests passed, including substitutions, omissions, additional glyphs, ambiguous matches, conflicting categories, draft reuse, and preservation of manually edited drafts.
- The reported detail screenshot was tested with the pinned OCR engine, both as a game-panel crop and as a detail crop. Both returned the correct name, category and two original attributes with a review warning. A previously unclassified scan was restaged in place and confirmed as a single inventory record.

## v0.6.3 verification

- 156 unit and regression tests passed. Category regressions cover a complete scan with an unknown badge, recognized badge corrections, conflicting sources, suppression of known legacy mistakes, correction with the original item ID and quantity, and manually verified custom categories.
- Actual RapidOCR on the reported screenshot reproduced a misread category badge and clipped name. Both a game-panel crop and the smaller detail crop produced the correct category and name with a review warning and two parsed attributes.
- Existing records under explicitly recognized misread categories are withheld from recommendations until corrected. No database schema or dependency changes.

## v0.6.2 verification

- 152 unit and regression tests passed (136 existing plus 16 new). New checks cover twelve generic season names, category-only seeding, additive names-table migration with stable IDs/counts/drafts/settings, ambiguous learned names, catalog precedence, clear/reset behavior, fixed attribute choices despite pending or confirmed typos, wrong units and preserved direction overrides.
- OCR tests cover exact generic season names, bounded explicit rare-glyph corrections with review warnings, unrecognized badge recovery, excluding ASCII power icons from separate names and correctly ordered multiline names.
- Actual RapidOCR on nine supplied images produced one overview, two details and six two-sided comparisons. After name parsing and explicit corrections, every displayed item could be assigned to its corresponding new-season slot. This does not assert that every attribute or number was read correctly; low-confidence and unknown effect text still needs review. Only generic name/category metadata is added to source, not owned quantities, powers or stat rolls.
- Traditional/simplified native Tk integration verified that editor options, single/multi-goal choices and rule rows exclude OCR and legacy typos; original erroneous records remain intact. Correcting a draft, custom pending text without vocabulary growth, clean exported rule metadata with lossless item content, invalid old goals blocked pending reconfiguration, seeded name lookup and restart all passed. Existing bilingual v0.6.0 editing/count/group/import-export and small-window workflows were rerun.
- The selectable vocabulary is fixed at 35 name/unit pairs. Legacy internal rule data is retained for compatibility; filtered choices do not delete or rewrite old inventory. JSON remains v3. Only the additive collection_names table is new; dependencies are unchanged.
- QA used Linux virtual displays; Windows/Taobao DPI and rendering still require on-device testing. Private screenshots, OCR observations and QA artifacts are excluded from the repository. New tests use synthetic stat values.

## v0.6.1 verification

- 136 unit and regression tests passed (122 existing plus 14 new). Synthetic tests cover one/both misread comparison headers with positional context, rejecting unrelated/multi-error/appraisal headers, wrapped adjacent effects, fine-quality two-effect completeness, low-confidence review, Tcl dropdown handling, preserving actual modals and finishing failed capture tickets immediately.
- Actual RapidOCR on the two newly supplied comparison images now parses both sides: five/three and five/two attributes. Lower-confidence wrapped text remains subject to review; successful panel detection does not assert all OCR text is certain.
- Traditional/simplified virtual-display integration reproduced the original Python `KeyError` with a real posted ttk ComboboxPopdown, then verified safe unposting without changing selection. One-shot and continuous workers captured pixel-exact frames with the selector open, defaulted to the right candidate and retained both records. These UI checks replay the actual OCR output through the parser; they do not mock native grabs or screen capture.
- Real modal dialogs remained open and returned an immediate blocked-ticket error. Both UI workflows finished without error logs, capture timeout or saved screenshots. Existing real OCR occlusion-capture integration was rerun for auto-docking and temporary-hide fallback.
- No dependencies or database schema changed. Private screenshots, logs, paths and inventory observations are excluded from published source; new repository fixtures are synthetic.
- Tests run on Linux/Tk virtual displays. The Windows-specific environment from the supplied log has not been executed here.

## v0.6.0 verification

- 122 unit and regression tests passed on Python 3.12 (95 existing plus 27 new).
- Additive SQLite migration verifies stable existing IDs, blank-level fingerprints, quantities and settings; optional levels round-trip through inventory, drafts and JSON v3. Existing JSON v1/v2 imports remain supported.
- Duplicate handling covers exact partial rereads, conservative typo hints, ambiguous candidates, changed values/units/scopes, alias adoption and restart, target edits/deletion, stale acceptance rejection, manual draft protection, correcting a suspected draft without losing quantities, and clearing alias rows.
- Catalog tests cover twelve slots, two explicit groups, existing-slot preservation and separate equipped state. Preview tests cover right-first selection, preserving manual left selection on the same candidate, and returning right on a changed candidate. Overview screens do not create incomplete inventory records.
- Read-only removal impact tests cover per-slot attribute losses, lower-is-better rules, unknown/missing alternatives, selected-scope weighted scores, partial quantities and no database mutation. Existing conservative recycling policy is unchanged.
- Traditional/simplified Tk integration checks actual row add/update/delete and save of the last edit, name/quality/level persistence, right-candidate preview behavior, suspected-record adoption with no repeated draft or count increment, group filters and restart, permanent separated counts, JSON v3 import/export and read-only impact inspection without stopping monitoring or changing tabs.
- Main action buttons fit at 470x640 and 430x600; editor and inventory layouts were visually reviewed. Existing inline-inventory, live-worker quick-confirm and database-management GUI workflows were rerun. Actual RapidOCR capture integration was rerun with auto-docking and temporary-hide fallback, including continuous and one-shot captures and no saved screenshots.
- QA ran on Linux virtual displays; Windows/Taobao DPI, foreground behavior, actual topmost behavior and window restoration still require Windows testing. Dependency pins are unchanged. User screenshots, inventories and QA captures are not included in source changes.

## Earlier verification

- 95 unit and regression tests passed (Python 3.12).
- New multi-goal tests verify exact additive weighted results against exhaustive slot combinations, priority changes, decimal precision, lower-is-better rules, separate units, missing targets, unknown directions, unconfirmed exclusion, equipped tie preference and per-goal totals.
- Recycling tests now require a same-slot single-item full replacement and cover compromise preservation, added drawbacks/unknown effects, exact effect scopes, partial quantities and batch removal of all possible substitutes. The former independent-per-stat substitution expectation intentionally changed to multi-purpose retention.
- Actual RapidOCR on the new replacement screenshot produced left 4/right 5 attributes. The new left name inherited the known right-side slot; an OCR typo in soldier text is still subject to review. Fixture regressions verify both unknown, absent replacement title, category conflicts, repeated two-preview staging and learning a newly confirmed name for a future comparison. Only text/geometry fixtures are shipped.
- Traditional/simplified virtual-display integration used 99 inventory groups to exercise inline inspection with no stop/editor/tab jump, actual Down-key navigation, selected row/focus/scroll persistence during a new scan, inventory editor save/cancel return, detail collapsing, adding/updating weighted targets through the dialog, mode/goals restored after restart, compromise recycle protection, and topmost persisted and reapplied through the Tk attribute call. A real window manager's always-on-top behavior still needs Windows validation.
- Main-window buttons were checked at 470x640 and 430x600. Inventory and multi-plan layouts were rendered for visual review. Goal differences use percentage points; missing equipped state is shown as unknown.
- Re-ran existing draft CRUD/reset/import-export UI workflow, live-worker one-click confirmation in both languages, and real OCR occlusion capture integration after these changes. No dependency pins or database schema changes.
- Quick-confirm regressions verify explicit low-confidence/incomplete snapshot acceptance without mutating a live OCR object, atomic draft promotion and rule updates/rollback, existing counts retained, repeated confirmation deduplicated, missing/duplicate required fields rejected, stale/deleted snapshots rejected, auto-promoted drafts handled, and pending manual edits applied to their original record.
- Traditional and simplified live-worker UI integration clicked the actual confirm button: no stop call, editor or modal; same worker stayed active, later captures continued, right-side selection survived repeated compare scans, and duplicate clicks did not add records. The separate edit button stopped monitoring and opened the existing editor as expected. Footer buttons and status were visible at 470x640 and 430x600. OCR outputs were supplied from the real-image fixture for this workflow test; OCR engine code is unchanged.
- Existing v0.3 checks below remain covered; the new workflow does not change dependencies or schema.
- Added regression checks for both CLEAR and RESET restarting item and draft IDs after reopening, ordinary deletion/recycling preserving non-reuse, and failed resets rolling back both records and sequence counters. UI clear/reset paths also verified fresh IDs start at 1.
- Existing six-screen fixtures retained; added an upright warehouse-detail OCR fixture with text and geometry only.
- Actual RapidOCR runs on the six original screenshots and the new warehouse screenshot verified the upright pipeline. The warehouse returned four distinct attributes: all-faction soldier destruction 2.74%, cavalry attack 9.88%, all-faction soldier defense 2.91%, food production 9.99%. Scope-text confidence remained low, correctly requiring review.
- Row-pairing regressions cover a missing middle value, malformed inverted numeric text, and warehouse comparison-footer boundaries. Numeric-only content is not guessed into attributes; irrelevant unsigned icon digits are ignored.
- SQLite checks cover draft restart persistence, exact and uniquely compatible subset deduplication, conservative conflicting-value handling, no quantity increments on reread, preservation of manual edits, atomic draft promotion/rollback, mixed draft/item deletion, stat cascade, reset/clear behavior, deleted-item edit references, bounded raw text, and a v0.2-style database without the drafts table.
- Linux virtual-display UI integration exercised scan-to-draft, restart, four-stat review-to-inventory, manual mixed selection delete cancel/confirm, stale queued scan rejection, CLEAR cancel/wrong/correct confirmation, settings preserved by clear and removed by RESET, draft JSON export/import, and simplified UI. Main window remained 470x640.
- Capture integration deliberately covered the game with both the assistant and an owned dialog. Auto-docking and temporary-hide fallback returned pixel-exact images in continuous and single-shot capture, confirmed both gear records after repeated OCR, restored all windows, and wrote no screenshots.
- Runtime dependency pins are unchanged. The additive drafts table preserves previous inventory, settings and rules. Old misparsed records are not automatically rewritten.
- User-specific screenshots, QA database files and GUI captures are not distributed in the repository.
- Windows/Taobao client composition, foreground behavior, window restoration and DPI have not been verified on a Windows host here. Other apps covering the game are not hidden. Small or unusual glyphs can still be misread and require review.
- Game-side recycling success and item identity still require user confirmation; manual database deletion is a separate operation and never controls the game.

Run the repository tests with `python -m unittest discover -s tests -v`.

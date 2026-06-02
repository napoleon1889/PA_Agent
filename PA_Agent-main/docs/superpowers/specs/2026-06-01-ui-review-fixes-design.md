# UI Review Fixes Design

## Scope

This batch fixes the highest-impact issues found while comparing the UI implementation against the docs and reviewing the project:

- Restore usable settings access and remove dead model-selector behavior.
- Complete split-pane chart compatibility and mouse behavior.
- Sanitize follow-up JSONL records before writing them to disk.
- Preserve RQData bar timestamps and avoid treating every newest historical bar as forming.

Out of scope for this batch:

- Re-enabling AkShare in the UI.
- Refactoring the whole settings system.
- Changing local plaintext storage of `config/settings.json`.
- Reworking startup data-source connection behavior.

## UI Behavior

The main window will expose a real settings entry again. Missing API-key messages and other configuration prompts may continue to tell users to open Settings because that action will be available from the UI.

The model selector will no longer behave like an empty dropdown. Until a real model catalog exists, it should display the configured model and open Settings when clicked, allowing the user to edit the model there.

The chart widget will keep the current split-pane architecture:

- `_price_plot` renders candles, EMAs, decision lines, direction markers, sequence labels, tooltip, and crosshair.
- `_volume_plot` renders volume bars and stays X-linked to `_price_plot`.

For compatibility with existing tests and callers, `ChartWidget.getPlotItem()` will return `_price_plot`, and `ChartWidget.getViewBox()` will return `_price_plot.getViewBox()`.

Mouse hover will only show the price tooltip/crosshair when the cursor is inside the price plot viewbox. Hovering the volume pane will hide the price tooltip rather than mapping volume-pane coordinates into price space.

## Records

`PendingWriter.append_followup()` will sanitize the serialized `FollowupTurn` payload before appending it to `followups.jsonl`, using the same recursive sanitizer as full and partial records. This protects API keys or equivalent secrets that appear in user text, AI text, reasoning content, or metadata.

Existing tests that stated follow-up records were not required to sanitize will be updated to match the safer behavior.

## RQData

RQData normalization will preserve date/time information when reversing the DataFrame. Instead of `reset_index(drop=True)`, it will keep index values as columns so `_row_ts_ms()` can extract real timestamps.

Newest-bar forming detection will be timestamp-based. A bar is forming only when its open timestamp plus the configured timeframe duration is after the current clock time. Historical bars whose close time is already in the past will be marked closed.

If timestamp extraction fails, the code may still fall back to synthetic timestamps, but that path should be the exception rather than the normal RQData path.

## Tests

Focused verification will cover:

- Existing chart fit-view tests with the restored compatibility API.
- Chart no-order overlay behavior through `getPlotItem()`.
- Follow-up JSONL sanitization.
- RQData timestamp preservation and closed/forming classification using mocked DataFrame input.

Manual UI verification should confirm:

- Settings is reachable from the top UI.
- Clicking the model pill opens Settings until model groups are implemented.
- Price tooltip does not appear while hovering the volume pane.

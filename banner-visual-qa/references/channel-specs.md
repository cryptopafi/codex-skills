# Banner Channel Presets

These presets are defaults for SMSads / Rewards Affiliates banner QA. Override any value when the campaign owner provides a stricter spec.

| Preset | Width | Height | Aspect | Format | Max KB | Notes |
|---|---:|---:|---|---|---:|---|
| `smsplus-800w` | 800 | 419 | 1.91:1 | jpg | 300 | VOX SMS+ recommended 800px width. |
| `smsplus-min` | 600 | 315 | 1.91:1 | jpg | 300 | VOX SMS+ minimum. |
| `push-1440x720` | 1440 | 720 | 2:1 | jpg | 150 | VOX push big picture target. |
| `rcs-square` | 1080 | 1080 | 1:1 | jpg | 100 | RCS carousel/rich card default. |
| `rcs-4x3` | 1440 | 1080 | 4:3 | jpg | 100 | RCS rich card default. |
| `whatsapp-header` | 800 | 450 | 16:9 | jpg | 200 | Practical lightweight WhatsApp header default. |
| `whatsapp-status` | 1080 | 1920 | 9:16 | jpg | 300 | Story/status format. |
| `inapp-interstitial` | 1080 | 1920 | 9:16 | jpg | 300 | Mobile portrait interstitial. |
| `iab-300x250` | 300 | 250 | 6:5 | jpg | 150 | Medium rectangle. |
| `iab-250x250` | 250 | 250 | 1:1 | jpg | 150 | Square display creative. |
| `iab-320x50` | 320 | 50 | 6.4:1 | jpg | 150 | Mobile banner. |
| `iab-320x100` | 320 | 100 | 3.2:1 | jpg | 150 | Large mobile banner. |

## QA Policy

- Exact dimensions are required unless the channel explicitly allows flexible height.
- File-size limits are treated as hard failures.
- OCR is advisory when unavailable, but expected-copy mismatch is a hard failure when OCR runs successfully.
- Visual inspection is always required after automated QA.

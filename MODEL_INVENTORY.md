# Model & Asset Inventory Report

Generated on `2026-12-29` from recursive inspection of `C:\Users\YASHRAJ\Desktop\AI_Ocean_Intelligence_Development\models\` and `ai_service/`.

## Location intelligence update (2026-12-30)

No model architecture, weights, checkpoint, preprocessing, label map, or inference route changed in the location-first implementation batch. Existing six models remain the same. User-confirmed incident coordinates are stored separately from model evidence; nearby-map display is not model output or proof of an environmental violation.

## Runtime audit notes (2026-12-29)

- Existing checkpoints remain in place. Coral bleaching loads the local BioCLIP base and the ReefNet LoRA once into the process registry; strict verification remains 386/386 trained tensors. The service serializes model calls and runs them in a worker thread so inference does not block the ASGI event loop.
- CPU PyTorch thread count is capped at `min(8, logical CPU count)` by default (`OCEAN_TORCH_NUM_THREADS` overrides it). This is a contention control, not a claimed speedup; timings below must be measured on the host.
- Marine debris class names and indexes come from the loaded checkpoint (`model.names`). The checkpoint has one bundled smoke image, not a labeled positive/negative evaluation set. An uploaded image with no detections cannot establish model failure without a supported-domain labeled sample.
- Marine animals uses the 29 names embedded in the loaded YOLO checkpoint. It is a deep-sea benthic detector, not a universal wildlife model. Boxes below the API's default 0.65 presentation threshold are retained as unverified but excluded from `detection_count`.
- CoralscapesV2 has 96 label IDs, 0–95 (including `unlabeled`); it is not a 10-class model. The number of classes present varies by image.
- Training-time band order / normalization metadata for the bundled HAB checkpoint is not present in the checkpoint state dict or workspace. The current service reads the 10 GeoTIFF bands in file order and divides values by 10,000; this is an unverified training preprocessing assumption and requires source training config to validate.

## Imported Container Audit Notice (2026-12-30 — Batch 2/3)

- **Checkpoint presence in this container:** All trained weight files (`*.pt`, `*.pth`, `*.safetensors`) are excluded by `.gitignore` and are **not present** in this imported workspace. The SHA-256 hashes in the table below come from the historical Windows author inspection (`C:\Users\YASHRAJ\Desktop\...`) and were **not** re-verified here.
- **Sample inputs present in this container:** `ai_service/debris.jpg`, `ai_service/tests/samples/fathomnet_benthic_sample.jpg`, `models/oil_spill/sentinel1_oil_test.tif`, and `models/HAB/sentinel2_hab_test.tif` are present; live 6-model inference could **not** execute here because model weights and Python ML dependencies (`pip`/`pytest`/`torch`) are absent.
- **No model changes:** Batch 2, Batch 3, and the Consolidated Final Implementation made no edits to model architectures, checkpoints, preprocessing, or label maps.
- **Orchestration & live audit API:** `ai_service/routers/model_orchestration_router.py` exposes `GET /api/v1/models/inventory?verify_sha256=`, `GET /api/v1/models/readiness`, and admin-only `POST /api/v1/models/{model_key}/probe`, surfacing real-time checkpoint presence, optional cached SHA-256 verification, and separate honest Module 9 coral disease status (`not_implemented_model_not_selected`).
- **Loader honesty & strict validation (2026-12-30):** `/api/health`, `/api/v1/coral-bleaching/health`, and `/api/v1/marine-animals/health` never report `"loaded"` solely because checkpoint files exist; unloaded checkpoints under `LAZY_LOAD_MODELS=true` report `"not_loaded"`. `load_marine_animals_model()` strictly verifies `model.names` contains 29 classes before marking `"loaded"`, and `_record_failed()` now logs the full traceback. `ai_service/scripts/audit_connectivity.py` verifies Module 5 LoRA, BioCLIP base weights, and Module 10 YOLO11x SHA-256 hashes locally on the host.

## Core Trained Checkpoints & Sample Assets (Historical Windows Author SHA-256)

| Module | File Path | Size (Bytes / MB) | Architecture / Type | SHA-256 |
| --- | --- | --- | --- | --- |
| **1. Marine Debris** | `models/marine_debris/fathomnet_trash_yolov8x.pt` | `136,708,926` (130.38 MB) | YOLOv8x (FathomNet Trash Detector checkpoint) | `DEEBCCED65EC08042D982522DD5326B0137B0B7935BF41ED51A10E714D54226E` |
| **1. Marine Debris** | `ai_service/debris.jpg` | `33,179` (0.03 MB) | Sample RGB JPEG image | *(sample)* |
| **2. Oil Spill** | `models/oil_spill/oil_unet_best.pt` | `26,644,371` (25.41 MB) | U-Net++ (`timm-efficientnet-b0`, 3 classes) | `3CD5D7FDF973DF7C547A5032BB02D625E40D93A6F7A77C4E0C536C288F3A112F` |
| **2. Oil Spill** | `models/oil_spill/sentinel1_oil_test.tif` | `4,025,957` (3.84 MB) | Sample 2-band Sentinel-1 GeoTIFF | `F1D31BCE6C0998475D6E8B10AA5AC6A5BBA2A8130C03C0108921F87F4AE0D30E` |
| **3. HAB Detection** | `models/HAB/amfitrite_universal_model.pth` | `44,877,067` (42.80 MB) | ResNet18 (`in_chans=10`, `num_classes=2`, AMFITRITE) | `EE1A893B443A7E5A668AE5AD77EBD9223453ED43A2A82A46BFFBD92B41539476` |
| **3. HAB Detection** | `models/HAB/sentinel2_hab_test.tif` | `748,424` (0.71 MB) | Sample 10-band Sentinel-2 GeoTIFF (256×256) | `4982BD8C3484BB78735BDCE3C2651FE5F5CCCC762468F90ED34C144900FD6B6E` |
| **4. Coral Reef** | `models/coral_reef/model.safetensors` | `338,817,688` (323.12 MB) | SegFormer MiT-B5 (CoralscapesV2, 95 classes + unlabeled) | `B5699F60197F199B45904353DF4C6A163C5C4AB03357EE88BFC28BE152D207AC` |
| **4. Coral Reef** | `models/coral_reef/config.json` | `6,662` (0.01 MB) | Model config (`id2label` 0–95, `transformers_version: 5.13.0`) | `47446267794070DF5B6A5D3A9EA20F9B24A6A3E6729FF4F80EBB24F3CE1F5AE5` |
| **4. Coral Reef** | `models/coral_reef/preprocessor_config.json` | `373` (<0.01 MB) | `SegformerImageProcessor` config | `5EFB826F9A7F78C0316B914FE513A699A4410030110CEDE35F682055F22F0030` |
| **5. Coral Bleaching** | `models/coral_bleaching/bleaching_bioclip_lora_best.pt` | `94,527,822` (90.15 MB) | BioCLIP 2.5 ViT-H/14 ReefNet Bleaching LoRA (`r=32, alpha=64`, 384 LoRA + 2 classifier = 386 tensors) | `D77B7A9737A66BE714FAF3CC4CCDC96EC403990604187F49C35128BA4AC005E3` |
| **5. Coral Bleaching** | `models/coral_bleaching/bioclip-2.5-vith14/open_clip_model.safetensors` | ~3.67 GB | Base `imageomics/bioclip-2.5-vith14` weights (MIT license; only `visual.*` 392 tensors streamed via `safe_open`) | `C38FB71167ECC4D150E29EEE15D3D7F48AA52B4CD06968E63785C9048E57A48E` |
| **5. Coral Bleaching** | `models/coral_bleaching/bioclip-2.5-vith14/open_clip_config.json` | *(config)* | OpenCLIP ViT-H/14 model & preprocessing config | — |
| **10. Marine Animals** | `models/marine_animals/mbari_benthic_supercategory_yolo11x.pt` | `114,441,515` (109.14 MB) | FathomNet 2025 MBARI Benthic Supercategory Detector (`YOLO11x`, 29 classes, `CC-BY-4.0`) | `65DFBFAD13CA1BD6DDF70268761D8E9FBC66B7605112A5975296B07ABA1AFD22` |
| **10. Marine Animals** | `models/marine_animals/benthic_supercategory_detector.yaml` | *(config)* | Class names YAML (IDs 0–28) | — |
| **10. Marine Animals** | `ai_service/tests/samples/fathomnet_benthic_sample.jpg` | *(sample)* | Real FathomNet validation tile (`480×252`) | — |

## Code & Data Modules

| Module | File Path | Size (Bytes) | Role | SHA-256 |
| --- | --- | --- | --- | --- |
| **6. Weather** | `models/cyclone_weather/imd_api.py` | `563` | IMD `cityforecast` API client | `2D1511F00695FEF1092386F17BA7052B32BCD13AD92C2A6B25F2CB573C30F27A` |
| **6. Weather** | `models/cyclone_weather/weather_risk.py` | `2,992` | Rule-based color warning classifier (`LOW`/`MODERATE`/`HIGH`/`SEVERE`) | `1BE0EFEC4B7D4469D6E53A20E0C0B54ECBD3A4D9A04A3AADDE2D923C889F1E7E` |
| **7. Vessels** | `models/vessel_tracking/gfw_api.py` | `4,254` | Global Fishing Watch API v3 client & normalizer | `C2E6416222892A541EF4AA52952FA9E81B6C57E02791D0EDDCF4CF9818D13CF5` |
| **7. Vessels** | `models/vessel_tracking/vessel_service.py` | `1,311` | Service wrapper for GFW fishing events | `29CF57679087C5EA6B6FA336E128333AE20760FEB565DAD618C8B7DD105C025D` |
| **7. Vessels** | `models/vessel_tracking/vessel_routes.py` | `1,012` | Original FastAPI router | `15B6D34CAE054AAD03A9683B95F268788E51A6C8611D57FE04A82D8F7037C648` |
| **7. Vessels** | `models/vessel_tracking/vessel_tracking.py` | `4,401` | AIS normalization, haversine speed & history helpers | `B810CC41DA7C789D6D47AC414B497603C0AA4537D1B99C430EC96811FD2E68AF` |
| **7. Vessels** | `models/vessel_tracking/gfw_activity_snapshot.json` | `5,691` | Real saved historical GFW snapshot (5 events, Jan 2025) | `01563CAE2BF058F0E07F885CD7FAB2711D35618BFF943AC13790FC7EBDA78347` |
| **7. Vessels** | `models/vessel_tracking/gfw_fishing_events.json` | `12,092` | Raw saved GFW fishing events JSON | `1A0BAD0EB3B58D878449361481DFBA3D47393598B27D44676C5483796BF6C897` |
| **7. Vessels** | `models/vessel_tracking/fishing_risk_screening.json` | `1,523` | Saved preliminary screening output | `D4AADECB01F315D48A18250F349BC1A0CA79FEC06B932BF0EDC9DBFB84810119` |
| **7. Vessels** | `models/vessel_tracking/vessel_history.json` | `748` | Sample AIS track fixture | `6D72156FF6D50BAF60AACB55A2DE8E91EE5C4FFEFE1A8EB956C44E20A139E622` |
| **8. IUU** | `models/illegal_fishing/illegal_fishing.py` | `2,841` | Preliminary IUU risk-screening logic | `D3BA273870FEB6607C1154B6D11D3C19860C820C87336C15FDCBE19A74F2C1E2` |
| **8. IUU** | `models/illegal_fishing/illegal_fishing_routes.py` | `1,410` | Original FastAPI router (`GET /health`, `POST /analyze`) | `FF2C53113E312528579FF550185BECEB3E78F9CC67D7DA80F6B45397268D96BA` |
| **8. IUU** | `models/illegal_fishing/illegal_fishing_persistence_routes.py` | `4,240` | MongoDB persistence router (`POST /save`, `GET /history`) | `4BA4B0DDB8192B176D54DC37D385068FC50BB34327CC27AC9FEDCB24A100F4A4` |
| **8. IUU** | `models/illegal_fishing/gfw_mpa_reference.json` | `1,899,947` | 17,524 GFW MPA `{label, id}` records (**no polygon geometry**) | `2ADE245B736E6FB61AF6435047DF33046197430890EB9D6034E7FA6FC284BE17` |
| **8. IUU** | `models/illegal_fishing/final_fishing_assessment.json` | `1,603` | Saved assessment summary (5 vessels) | `C1800361AB895F1FD39CF82A828B1B990A27E78A2076E563671652772E8DD557` |
| **8. IUU** | `models/illegal_fishing/protected_area_spatial_results.json` | `1,173` | Saved vessel-to-MPA spatial check output | `530D3933CCAB278AF130DE3C46E762943AE9512EAC07098A48A7E52383177124` |

## Missing / Not Bundled Assets

- **Module 8 — Argentine Protected-Area Polygon Files**: Raw GeoJSON polygon boundaries for the two Argentine MPAs are NOT bundled in `models/illegal_fishing/` (only `gfw_mpa_reference.json` IDs/labels).
- **Module 9 — Coral Health / Disease**: No open, verified pretrained multi-class coral disease image classifier (e.g., black band, white band, SCTLD) exists in the workspace or as a plug-and-play Hub model without duplicating Module 5 binary bleaching.
- **Node.js / Express Backend**: Not present in workspace.

## Integration Audit Note (2026-12-30)

The frontend/backend integration changes did not modify model implementation files, model checkpoints, or the serialized inference worker. The backend used for HTTP/UI verification was started with `LAZY_LOAD_MODELS=true` because no backend process was already running; its health endpoint therefore correctly reported `0/6` models loaded. This was a connectivity test process, not a checkpoint verification run. Normal startup through `start_ai_service.bat` uses the configured default and loads the model registry as documented above.

import { Fish } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { marineAnimalsService } from '../services/index.js';
import { MarineAnimalResults } from '../components/results/MarineAnimalResults.jsx';
import { MonitoringModulePage } from './templates/MonitoringModulePage.jsx';

export default function MarineAnimalsPage() {
  return (
    <MonitoringModulePage
      moduleMeta={getModuleById('marine-animals')}
      service={marineAnimalsService}
      icon={Fish}
      inputMode="imagery"
      inputTitle="Marine Wildlife Imagery Upload"
      inputDescription="Upload a deep-sea benthic ROV or underwater image for detection via POST /api/v1/marine-animals/detect (FathomNet 2025 MBARI YOLO11x, 29 supercategories)."
      acceptedFiles="image/png,image/jpeg,image/webp,image/bmp,.png,.jpg,.jpeg,.webp,.bmp"
      uploadPrompt="Select an underwater marine imagery frame"
      uploadHint="PNG, JPEG, WEBP, BMP · sent as multipart field 'file'"
      inputNotice="License: CC-BY-4.0 (FathomNet / MBARI). Detects 29 benthic supercategories (bony fishes, sharks, rays, corals, sponges, crabs, sea stars, etc.). Does NOT support marine mammals (whales/dolphins), sea turtles, or seabirds."
      outputSubtitle="Returns bounding boxes, 29-class labels, confidence scores, and backend-rendered annotated PNG overlay"
      renderResult={(data, meta) => <MarineAnimalResults data={data} meta={meta} />}
      kpis={[
        { label: 'Architecture', sublabel: 'YOLO11x (imgsz 640)', accent: 'teal' },
        { label: 'Supported Classes', sublabel: '29 benthic supercategories', accent: 'cyan' },
        { label: 'License', sublabel: 'CC-BY-4.0 (FathomNet)', accent: 'slate' },
        { label: 'Validation mAP@0.5', sublabel: 'Upstream FathomNet ~0.693', accent: 'amber' },
      ]}
      parameterFields={[]}
      columns={[
        { key: 'id', label: 'Sighting ID', mono: true },
        { key: 'observedAt', label: 'Observed At', mono: true },
        { key: 'species', label: 'Supercategory' },
        { key: 'count', label: 'Count', align: 'right', mono: true },
        { key: 'confidence', label: 'Confidence', align: 'right', mono: true },
        { key: 'location', label: 'Coordinates', mono: true },
      ]}
    />
  );
}

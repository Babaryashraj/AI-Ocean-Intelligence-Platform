import { ThermometerSun } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { coralBleachingService } from '../services/index.js';
import { CoralBleachingResults } from '../components/results/CoralBleachingResults.jsx';
import { MonitoringModulePage } from './templates/MonitoringModulePage.jsx';

export default function CoralBleachingPage() {
  return (
    <MonitoringModulePage
      moduleMeta={getModuleById('coral-bleaching')}
      service={coralBleachingService}
      icon={ThermometerSun}
      inputMode="imagery"
      inputTitle="Coral Colony RGB Image"
      inputDescription="Upload a coral colony image for binary bleaching classification via POST /api/v1/coral-bleaching/detect (BioCLIP 2.5 ViT-H/14 + ReefNet LoRA)."
      acceptedFiles="image/png,image/jpeg,image/webp,image/bmp,.png,.jpg,.jpeg,.webp,.bmp"
      uploadPrompt="Select a coral colony RGB image"
      uploadHint="PNG, JPEG, WEBP, BMP · sent as multipart field 'file'"
      inputNotice="Uses strict CompatibleMultiheadAttention LoRA loading (386/386 tensors verified: 384 LoRA + 2 classifier). Binary classes: healthy hard coral vs bleached hard coral. Not a coral disease diagnosis."
      outputSubtitle="Returns model, prediction, confidence, class probabilities, strict tensor count, and validation warning"
      renderResult={(data, meta) => <CoralBleachingResults data={data} meta={meta} />}
      kpis={[
        { label: 'Model Backbone', sublabel: 'BioCLIP 2.5 ViT-H/14', accent: 'cyan' },
        { label: 'LoRA Tensors', sublabel: '384 adapter + 2 head', accent: 'teal' },
        { label: 'Classes', sublabel: 'Healthy vs Bleached', accent: 'amber' },
        { label: 'Assessment Scope', sublabel: 'Binary bleaching only', accent: 'slate' },
      ]}
      parameterFields={[]}
      columns={[
        { key: 'id', label: 'Assessment ID', mono: true },
        { key: 'station', label: 'Station', mono: true },
        { key: 'assessedAt', label: 'Assessed At', mono: true },
        { key: 'severity', label: 'Prediction' },
        { key: 'confidence', label: 'Confidence', align: 'right', mono: true },
      ]}
    />
  );
}

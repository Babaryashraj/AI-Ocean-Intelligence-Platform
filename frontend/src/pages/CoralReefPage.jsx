import { Flower2 } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { coralReefService } from '../services/index.js';
import { CoralReefResults } from '../components/results/CoralReefResults.jsx';
import { MonitoringModulePage } from './templates/MonitoringModulePage.jsx';

export default function CoralReefPage() {
  return (
    <MonitoringModulePage
      moduleMeta={getModuleById('coral-reef')}
      service={coralReefService}
      icon={Flower2}
      inputMode="imagery"
      inputTitle="Reef Survey RGB Image"
      inputDescription="Upload a coral reef RGB image for segmentation via POST /api/coral-reef/segment using multipart field 'file'."
      acceptedFiles="image/png,image/jpeg,image/webp,image/bmp,.png,.jpg,.jpeg,.webp,.bmp"
      uploadPrompt="Select a coral reef RGB image"
      uploadHint="Supported RGB images (PNG, JPEG, WEBP, BMP) · sent as multipart field 'file'"
      inputNotice="Input is converted to RGB using PIL Image processing on the FastAPI backend. Requests include_mask=true to display a deterministic colorized segmentation mask alongside class statistics."
      outputSubtitle="Returns model, image_size, mask_size, unique classes, colorized mask overlay, and validation warning"
      renderResult={(data, meta) => <CoralReefResults data={data} meta={meta} />}
      kpis={[
        { label: 'Sites Monitored', sublabel: 'Active reef stations', accent: 'teal' },
        { label: 'Live Coral Cover', unit: '%', sublabel: 'Mean benthic ratio', accent: 'cyan' },
        { label: 'Surveys Logged', sublabel: 'Total backend runs', accent: 'slate' },
        { label: 'Reef Health Alerts', sublabel: 'Requires field check', accent: 'amber' },
      ]}
      parameterFields={[
        { name: 'siteCode', label: 'Reef Site Code', placeholder: 'e.g. RF-IN-01' },
        { name: 'depthM', label: 'Transect Depth (m)', type: 'number', placeholder: 'e.g. 12' },
      ]}
      columns={[
        { key: 'id', label: 'Survey ID', mono: true },
        { key: 'siteCode', label: 'Site Code', mono: true },
        { key: 'surveyedAt', label: 'Survey Date', mono: true },
        { key: 'coralCover', label: 'Cover (%)', align: 'right', mono: true },
        { key: 'dominantClass', label: 'Dominant Substrate' },
        { key: 'status', label: 'Condition' },
      ]}
    />
  );
}

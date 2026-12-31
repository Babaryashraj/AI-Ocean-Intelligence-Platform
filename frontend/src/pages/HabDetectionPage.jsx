import { Activity } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { habService } from '../services/index.js';
import { HabDetectionResults } from '../components/results/HabDetectionResults.jsx';
import { MonitoringModulePage } from './templates/MonitoringModulePage.jsx';

const GEOTIFF_EXT_REGEX = /\.(tif|tiff)$/i;

function validateHabGeoTiff(file) {
  const fileName = file?.name || '';
  const mimeType = file?.type || '';

  if (/\.(jpe?g|png|webp|gif|bmp)$/i.test(fileName) || /^image\/(jpeg|png|webp|gif|bmp)$/i.test(mimeType)) {
    return `Rejected "${fileName}": ordinary JPG/PNG images are not supported by POST /api/hab/detect. Please upload a 10-band Sentinel-2 GeoTIFF (.tif or .tiff) measuring 256 × 256.`;
  }

  if (!GEOTIFF_EXT_REGEX.test(fileName)) {
    return `Unsupported file "${fileName}". Only GeoTIFF files (.tif or .tiff) with 10 Sentinel-2 bands and 256 × 256 dimensions are accepted.`;
  }

  return null;
}

export default function HabDetectionPage() {
  return (
    <MonitoringModulePage
      moduleMeta={getModuleById('hab-detection')}
      service={habService}
      icon={Activity}
      inputMode="imagery"
      inputTitle="Sentinel-2 GeoTIFF Input"
      inputDescription="Upload a 10-band Sentinel-2 GeoTIFF (256 × 256) for HAB classification via POST /api/hab/detect."
      acceptedFiles=".tif,.tiff,image/tiff"
      uploadPrompt="Select a 10-band Sentinel-2 GeoTIFF (.tif / .tiff)"
      uploadHint="Required: .tif / .tiff · 10 bands · 256 × 256 · multipart field 'file'"
      inputNotice="Input requirements: GeoTIFF (.tif or .tiff) with exactly 10 Sentinel-2 bands and 256 × 256 image dimensions. Band count and dimensions are verified by the FastAPI backend on upload."
      validateFile={validateHabGeoTiff}
      outputSubtitle="Verified FastAPI schema: model, prediction (HAB/NON-HAB), probabilities, input_bands, image_size, and warning"
      renderResult={(data, meta) => <HabDetectionResults data={data} meta={meta} />}
      kpis={[
        { label: 'Active Bloom Zones', sublabel: 'Detected anomalies', accent: 'teal' },
        { label: 'Peak Chl-a', unit: 'mg/m³', sublabel: 'Measured concentration', accent: 'cyan' },
        { label: 'Affected Area', unit: 'km²', sublabel: 'Estimated bloom extent', accent: 'amber' },
        { label: 'Last Pass', sublabel: 'Latest observation', accent: 'slate' },
      ]}
      parameterFields={[
        { name: 'coastline', label: 'Coastal Sector', placeholder: 'e.g. Malabar Shelf' },
        { name: 'product', label: 'Ocean-Color Product', placeholder: 'e.g. L2 Chl-a' },
      ]}
      columns={[
        { key: 'id', label: 'Event ID', mono: true },
        { key: 'observedAt', label: 'Observed At', mono: true },
        { key: 'sector', label: 'Coastal Sector' },
        { key: 'chlA', label: 'Chl-a (mg/m³)', align: 'right', mono: true },
        { key: 'severity', label: 'Alert Tier' },
        { key: 'status', label: 'Status' },
      ]}
    />
  );
}

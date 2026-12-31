import { Droplets } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { oilSpillService } from '../services/index.js';
import { OilSpillResults } from '../components/results/OilSpillResults.jsx';
import { MonitoringModulePage } from './templates/MonitoringModulePage.jsx';

const GEOTIFF_EXT_REGEX = /\.(tif|tiff)$/i;

function validateSentinelGeoTiff(file) {
  const fileName = file?.name || '';
  const mimeType = file?.type || '';

  if (/\.(jpe?g|png|webp|gif|bmp)$/i.test(fileName) || /^image\/(jpeg|png|webp|gif|bmp)$/i.test(mimeType)) {
    return `Rejected "${fileName}": ordinary JPG/PNG images are not supported by POST /api/oil-spill/detect. Please select a two-band Sentinel-1 GeoTIFF file (.tif or .tiff).`;
  }

  if (!GEOTIFF_EXT_REGEX.test(fileName)) {
    return `Unsupported file "${fileName}". Only two-band Sentinel-1 GeoTIFF files (.tif or .tiff) are accepted.`;
  }

  return null;
}

export default function OilSpillPage() {
  return (
    <MonitoringModulePage
      moduleMeta={getModuleById('oil-spill')}
      service={oilSpillService}
      icon={Droplets}
      inputMode="imagery"
      inputTitle="Sentinel-1 GeoTIFF Input"
      inputDescription="Upload a two-band Sentinel-1 GeoTIFF (.tif or .tiff) for oil spill segmentation via POST /api/oil-spill/detect."
      acceptedFiles=".tif,.tiff,image/tiff"
      uploadPrompt="Select a two-band Sentinel-1 GeoTIFF (.tif / .tiff)"
      uploadHint="Only .tif / .tiff files accepted · sent as multipart field 'file'"
      inputNotice="Required input: two-band Sentinel-1 GeoTIFF (.tif or .tiff). Ordinary JPG and PNG images are rejected before upload. Backend band validation still runs server-side."
      validateFile={validateSentinelGeoTiff}
      outputSubtitle="Returns model, classes, pixel counts, oil probability, WGS84 bounds, optional mask PNG, and verification warning"
      renderResult={(data, meta) => <OilSpillResults data={data} meta={meta} />}
      kpis={[
        { label: 'Detected Slicks', sublabel: 'Flagged events', accent: 'amber' },
        { label: 'Estimated Area', unit: 'km²', sublabel: 'Total slick extent', accent: 'cyan' },
        { label: 'Look-Alike Excluded', sublabel: 'Post-screening count', accent: 'teal' },
        { label: 'Last Scene Run', sublabel: 'Latest inference time', accent: 'slate' },
      ]}
      parameterFields={[
        { name: 'aoi', label: 'Area of Interest', placeholder: 'e.g. Gulf Corridor' },
        { name: 'polarization', label: 'SAR Polarization', placeholder: 'e.g. VV / VH' },
      ]}
      columns={[
        { key: 'id', label: 'Slick ID', mono: true },
        { key: 'detectedAt', label: 'Detected At', mono: true },
        { key: 'areaKm2', label: 'Area (km²)', align: 'right', mono: true },
        { key: 'coordinates', label: 'Centroid', mono: true },
        { key: 'confidence', label: 'Confidence', align: 'right', mono: true },
        { key: 'verification', label: 'Verification' },
      ]}
    />
  );
}

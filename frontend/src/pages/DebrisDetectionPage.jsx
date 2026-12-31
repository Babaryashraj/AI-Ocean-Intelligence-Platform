import { Trash2 } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { debrisService } from '../services/index.js';
import { DebrisDetectionResults } from '../components/results/DebrisDetectionResults.jsx';
import { MonitoringModulePage } from './templates/MonitoringModulePage.jsx';

export default function DebrisDetectionPage() {
  return (
    <MonitoringModulePage
      moduleMeta={getModuleById('debris-detection')}
      service={debrisService}
      icon={Trash2}
      inputMode="imagery"
      inputTitle="Debris Imagery Upload"
      inputDescription="Select an ocean or shoreline image to submit to POST /api/marine-debris/detect using multipart field 'file'."
      outputSubtitle="Returns model, image_size, detection_count, bounding boxes, and optional annotated PNG overlay"
      renderResult={(data, meta) => <DebrisDetectionResults data={data} meta={meta} />}
      kpis={[
        { label: 'Detections Logged', sublabel: 'MongoDB record count', accent: 'cyan' },
        { label: 'High-Confidence Hits', sublabel: 'Verified threshold', accent: 'teal' },
        { label: 'Estimated Coverage', unit: 'km²', sublabel: 'Surface debris area', accent: 'amber' },
        { label: 'Last Survey', sublabel: 'Most recent timestamp', accent: 'slate' },
      ]}
      parameterFields={[
        { name: 'region', label: 'Basin / Region', placeholder: 'e.g. Arabian Sea' },
        { name: 'sensor', label: 'Sensor Source', placeholder: 'e.g. Sentinel-2 / Aerial' },
      ]}
      columns={[
        { key: 'id', label: 'Record ID', mono: true },
        { key: 'timestamp', label: 'Observed At', mono: true },
        { key: 'region', label: 'Region' },
        { key: 'classLabel', label: 'Debris Class' },
        { key: 'confidence', label: 'Confidence', align: 'right', mono: true },
        { key: 'coordinates', label: 'Coordinates', mono: true },
        { key: 'status', label: 'Review Status' },
      ]}
    />
  );
}

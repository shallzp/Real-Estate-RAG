import DatasetTable from '../../components/knowledge-base/DatasetTable.jsx';
import FileUpload from '../../components/knowledge-base/FileUpload.jsx';

export default function KnowledgeBasePage() {
  return (
    <div className="knowledge-base-layout">
      <FileUpload />
      <DatasetTable />
    </div>
  );
}

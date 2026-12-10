import DatasetTable from '../../components/knowledge-base/DatasetTable.jsx';
import FileUpload from '../../components/knowledge-base/FileUpload.jsx';
import IngestionStatus from '../../components/knowledge-base/IngestionStatus.jsx';

export default function KnowledgeBasePage() {
  return (
    <>
      <div className="page-heading">
        <h2>Knowledge Base</h2>
        <p>Manage documents used by the assistant.</p>
      </div>
      <div className="chat-window">
        <FileUpload />
        <IngestionStatus />
        <DatasetTable />
      </div>
    </>
  );
}

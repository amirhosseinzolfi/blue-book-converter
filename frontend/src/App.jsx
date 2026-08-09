import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { Upload, FileText, Globe, Volume2, Download, AlertCircle, Loader2 } from 'lucide-react';

const API_BASE = 'http://localhost:8000';

function App() {
  const [file, setFile] = useState(null);
  const [language, setLanguage] = useState('fa');
  const [tone, setTone] = useState('Professional and formal');
  const [jobs, setJobs] = useState([]);
  const [isUploading, setIsUploading] = useState(false);

  const fetchJobs = async () => {
    try {
      const res = await axios.get(`${API_BASE}/jobs`);
      setJobs(res.data);
    } catch (error) {
      console.error("Error fetching jobs", error);
    }
  };

  useEffect(() => {
    fetchJobs();
    const interval = setInterval(fetchJobs, 5000); // Polling as fallback
    return () => clearInterval(interval);
  }, []);

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!file) return;

    setIsUploading(true);
    const formData = new FormData();
    formData.append('file', file);
    formData.append('target_language', language);
    formData.append('tone', tone);

    try {
      await axios.post(`${API_BASE}/translate`, formData);
      setFile(null);
      fetchJobs();
    } catch (error) {
      console.error("Upload failed", error);
      alert("Failed to upload file");
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="min-h-screen p-8 max-w-5xl mx-auto flex flex-col gap-12">
      <header className="flex flex-col items-center gap-4 text-center mt-8">
        <div className="bg-blue-500/10 p-4 rounded-full">
          <Globe className="w-12 h-12 text-blue-400" />
        </div>
        <h1 className="text-4xl font-bold tracking-tight">AI Book Translator</h1>
        <p className="text-zinc-400 max-w-lg">
          Upload your PDF book and let our AI translate it fluently with full layout and image preservation.
        </p>
      </header>

      <main className="grid md:grid-cols-2 gap-12">
        <section className="bg-zinc-900 border border-zinc-800 rounded-2xl p-6 shadow-xl h-fit">
          <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
            <Upload className="w-5 h-5" /> New Translation
          </h2>
          <form onSubmit={handleUpload} className="flex flex-col gap-5">
            <div>
              <label className="block text-sm font-medium text-zinc-400 mb-2">Book PDF</label>
              <input
                type="file"
                accept="application/pdf"
                onChange={(e) => setFile(e.target.files[0])}
                className="w-full text-sm text-zinc-300 file:mr-4 file:py-2 file:px-4 file:rounded-full file:border-0 file:text-sm file:font-semibold file:bg-blue-500/10 file:text-blue-400 hover:file:bg-blue-500/20 cursor-pointer"
                required
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-zinc-400 mb-2">Target Language</label>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-4 py-2.5 text-zinc-100 focus:outline-none focus:ring-2 focus:ring-blue-500/50 transition-all"
              >
                <option value="fa">Persian (Farsi)</option>
                <option value="en">English</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-zinc-400 mb-2">Translation Tone</label>
              <input
                type="text"
                value={tone}
                onChange={(e) => setTone(e.target.value)}
                placeholder="e.g. Professional, Casual, Poetic..."
                className="w-full bg-zinc-950 border border-zinc-800 rounded-lg px-4 py-2.5 text-zinc-100 focus:outline-none focus:ring-2 focus:ring-blue-500/50 transition-all"
                required
              />
            </div>

            <button
              type="submit"
              disabled={!file || isUploading}
              className="mt-2 w-full bg-blue-500 hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed text-white font-medium py-2.5 rounded-lg transition-colors flex justify-center items-center gap-2"
            >
              {isUploading ? <Loader2 className="w-5 h-5 animate-spin" /> : 'Start Translating'}
            </button>
          </form>
        </section>

        <section className="flex flex-col gap-4">
          <h2 className="text-xl font-semibold mb-2 flex items-center gap-2">
            <FileText className="w-5 h-5" /> Your Books
          </h2>
          {jobs.length === 0 ? (
            <div className="text-center p-8 bg-zinc-900/50 border border-zinc-800 border-dashed rounded-2xl text-zinc-500">
              No translations yet. Upload a book to get started.
            </div>
          ) : (
            jobs.map((job) => (
              <JobCard key={job.id} job={job} onUpdate={fetchJobs} />
            ))
          )}
        </section>
      </main>
    </div>
  );
}

function JobCard({ job, onUpdate }) {
  const [liveJob, setLiveJob] = useState(job);

  useEffect(() => {
    // If the job is done or errored, we don't need SSE
    if (job.status === 'completed' || job.status === 'error') {
      setLiveJob(job);
      return;
    }

    const eventSource = new EventSource(`${API_BASE}/jobs/${job.id}/stream`);

    eventSource.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        setLiveJob(prev => ({ ...prev, ...data }));
        if (data.status === 'completed' || data.status === 'error') {
          eventSource.close();
          onUpdate();
        }
      } catch (err) {
        console.error("Error parsing SSE data", err);
      }
    };

    return () => {
      eventSource.close();
    };
  }, [job.id, job.status, onUpdate]);

  return (
    <div className="bg-zinc-900 border border-zinc-800 p-5 rounded-2xl shadow-sm flex flex-col gap-4 transition-all hover:border-zinc-700">
      <div className="flex justify-between items-start gap-4">
        <div>
          <h3 className="font-medium text-zinc-100 line-clamp-1" title={liveJob.filename}>{liveJob.filename}</h3>
          <div className="flex items-center gap-3 mt-1.5 text-xs text-zinc-500">
            <span className="flex items-center gap-1"><Globe className="w-3.5 h-3.5"/> {liveJob.target_language === 'fa' ? 'Persian' : 'English'}</span>
            <span className="flex items-center gap-1"><Volume2 className="w-3.5 h-3.5"/> {liveJob.tone}</span>
          </div>
        </div>

        {liveJob.status === 'completed' && (
          <a
            href={`${API_BASE}/download/${liveJob.id}`}
            className="flex-shrink-0 bg-blue-500/10 text-blue-400 hover:bg-blue-500 hover:text-white p-2 rounded-lg transition-colors"
            title="Download PDF"
            target="_blank" rel="noreferrer"
          >
            <Download className="w-5 h-5" />
          </a>
        )}
      </div>

      <div className="mt-2">
        <div className="flex justify-between text-xs mb-1.5 font-medium">
          <span className="text-zinc-400 capitalize">
            {liveJob.status === 'pending' ? 'Queued' : liveJob.status === 'processing' ? `Translating page ${liveJob.current_page || 0} of ${liveJob.total_pages || '?'}` : liveJob.status}
          </span>
          <span className="text-zinc-300">{Math.round(liveJob.progress)}%</span>
        </div>
        <div className="h-2 w-full bg-zinc-950 rounded-full overflow-hidden">
          <div
            className={`h-full rounded-full transition-all duration-500 ${liveJob.status === 'error' ? 'bg-red-500' : liveJob.status === 'completed' ? 'bg-green-500' : 'bg-blue-500'}`}
            style={{ width: `${Math.max(0, Math.min(100, liveJob.progress))}%` }}
          />
        </div>
        {liveJob.status === 'error' && (
          <p className="text-red-400 text-xs mt-2 flex items-center gap-1">
            <AlertCircle className="w-3.5 h-3.5" /> Translation failed
          </p>
        )}
      </div>
    </div>
  );
}

export default App;

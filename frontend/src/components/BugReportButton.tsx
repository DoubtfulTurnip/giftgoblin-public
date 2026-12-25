import React, { useState } from 'react';
import { Modal, Textarea, Button, Alert, Input } from './ui';
import api from '../services/api';
import { Bug } from 'lucide-react';

interface BugReportButtonProps {
  iconOnly?: boolean;
}

export function BugReportButton({ iconOnly = false }: BugReportButtonProps) {
  const [open, setOpen] = useState(false);
  const [reportType, setReportType] = useState<'bug' | 'feature'>('bug');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [success, setSuccess] = useState('');
  const [error, setError] = useState('');

  const handleClose = () => {
    setOpen(false);
    setTitle('');
    setDescription('');
    setError('');
    setSuccess('');
    setReportType('bug');
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!description.trim()) return;
    setSubmitting(true);
    setError('');
    try {
      const params = new URLSearchParams();
      if (title.trim()) params.append('title', title.trim());
      params.append('description', description.trim());
      params.append('report_type', reportType);
      // Never send bearer links, resource IDs, query parameters or fragments automatically.
      const area = window.location.pathname.split('/')[1];
      if (['setup', 'login', 'register', 'dashboard', 'wishlists', 'shared', 'price-tracker', 'achievements', 'settings', 'admin', 'groups', 'events', 'santa'].includes(area)) {
        params.append('page_url', `/${area}`);
      }
      await api.axios.post('/api/bugs', params, {
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      });
      setSuccess('Thank you for your feedback! Your report has been sent to the admin.');
      setTitle('');
      setDescription('');
      setTimeout(handleClose, 3000);
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to submit. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <>
      <button
        onClick={() => setOpen(true)}
        title="Report a bug or request a feature"
        aria-label="Feedback"
        className={iconOnly
          ? "p-2.5 rounded-lg text-text-muted hover:text-text-primary hover:bg-surface-overlay transition-colors min-h-[44px] min-w-[44px] flex items-center justify-center"
          : "flex items-center justify-center gap-1.5 px-2 sm:px-3 py-1.5 min-w-11 rounded-lg text-sm font-medium text-text-muted hover:text-text-primary hover:bg-surface-overlay border border-border transition-colors min-h-[44px]"
        }
      >
        {iconOnly ? <Bug className="h-4 w-4" /> : <><Bug className="h-3.5 w-3.5" /><span className="hidden sm:inline">Feedback</span></>}
      </button>

      <Modal isOpen={open} onClose={handleClose} title={reportType === 'bug' ? '🐛 Report a Bug' : '✨ Request a Feature'}>
        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Type toggle */}
          <div className="flex rounded-lg overflow-hidden border border-gray-200 dark:border-gray-700">
            <button
              type="button"
              onClick={() => setReportType('bug')}
              className={`flex-1 py-2 text-sm font-medium transition-colors ${reportType === 'bug' ? 'bg-red-500 text-white' : 'bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-700'}`}
            >
              🐛 Bug Report
            </button>
            <button
              type="button"
              onClick={() => setReportType('feature')}
              className={`flex-1 py-2 text-sm font-medium transition-colors ${reportType === 'feature' ? 'bg-goblin-600 text-white' : 'bg-white dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-700'}`}
            >
              ✨ Feature Request
            </button>
          </div>

          {error && <Alert variant="error">{error}</Alert>}
          {success && <Alert variant="success">{success}</Alert>}

          <Input
            label="Summary (optional)"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder={reportType === 'bug' ? 'e.g. Login button does nothing on mobile' : 'e.g. Dark mode for guest view'}
            maxLength={200}
          />

          <Textarea
            label={reportType === 'bug' ? 'What went wrong?' : 'What feature would you like?'}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder={reportType === 'bug'
              ? 'e.g. When I click the guest link Create button, nothing appears...'
              : 'e.g. I would love to be able to set a due date on wishlists...'
            }
            rows={5}
            maxLength={5000}
            required
          />

          <p className="text-xs text-gray-400">
            Your report will notify the admin. Its summary and description may be visible to others while open; do not include private details, personal links or credentials.
          </p>

          <div className="flex space-x-3 pt-1">
            <Button type="submit" loading={submitting} className="flex-1" disabled={!description.trim()}>
              Submit
            </Button>
            <Button type="button" variant="secondary" onClick={handleClose}>
              Cancel
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}

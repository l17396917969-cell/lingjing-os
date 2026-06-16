import { useCallback, useState } from 'react';
import { useNavigate } from 'react-router-dom';

export function buildAgentQueryPath(query: string) {
  return `/agent?q=${encodeURIComponent(query.trim())}`;
}

export function useHomeQuerySubmit() {
  const navigate = useNavigate();
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const submitQuery = useCallback(
    async (query: string) => {
      const trimmedQuery = query.trim();

      if (!trimmedQuery) {
        setSubmitError('请输入目标、问题或关键词');
        return false;
      }

      setIsSubmitting(true);
      setSubmitError(null);

      try {
        navigate(buildAgentQueryPath(trimmedQuery));
        return true;
      } catch (error) {
        setSubmitError(error instanceof Error ? error.message : '跳转失败，请稍后重试');
        return false;
      } finally {
        setIsSubmitting(false);
      }
    },
    [navigate],
  );

  return {
    submitQuery,
    isSubmitting,
    submitError,
    clearSubmitError: () => setSubmitError(null),
  };
}

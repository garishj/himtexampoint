import React, { useState, useEffect, useRef } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Progress } from '../../components/ui/progress';
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from '../../components/ui/alert-dialog';
import { Clock, AlertTriangle } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../lib/api';

function TakeTest() {
  const { testId } = useParams();
  const navigate = useNavigate();
  const [test, setTest] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [attempt, setAttempt] = useState(null);
  const [currentQuestion, setCurrentQuestion] = useState(0);
  const [answers, setAnswers] = useState({});
  const [timeRemaining, setTimeRemaining] = useState(0);
  const [showSubmitDialog, setShowSubmitDialog] = useState(false);
  const [violations, setViolations] = useState(0);
  const [loading, setLoading] = useState(true);
  const timerRef = useRef(null);

  useEffect(() => {
    startTest();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [testId]);

  useEffect(() => {
    const handleVisibilityChange = () => {
      if (document.hidden && test?.config?.proctoring_enabled) {
        logProctoringEvent('tab_switch');
      }
    };

    const handleContextMenu = (e) => {
      if (test?.config?.proctoring_enabled) {
        e.preventDefault();
        logProctoringEvent('context_menu');
      }
    };

    const handleCopy = (e) => {
      if (test?.config?.proctoring_enabled) {
        e.preventDefault();
        logProctoringEvent('copy_attempt');
      }
    };

    const handlePaste = (e) => {
      if (test?.config?.proctoring_enabled) {
        e.preventDefault();
        logProctoringEvent('paste_attempt');
      }
    };

    if (test?.config?.proctoring_enabled) {
      document.addEventListener('visibilitychange', handleVisibilityChange);
      document.addEventListener('contextmenu', handleContextMenu);
      document.addEventListener('copy', handleCopy);
      document.addEventListener('paste', handlePaste);
      
      if (test?.config?.require_fullscreen) {
        enterFullscreen();
      }
    }

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
      document.removeEventListener('contextmenu', handleContextMenu);
      document.removeEventListener('copy', handleCopy);
      document.removeEventListener('paste', handlePaste);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [test]);

  const startTest = async () => {
    try {
      const [testRes, attemptRes] = await Promise.all([
        api.get(`/tests/${testId}`),
        api.post('/attempts/start', { test_id: testId }),
      ]);
      
      setTest(testRes.data);
      setAttempt(attemptRes.data);
      
      // Fetch questions
      const questionsData = [];
      for (const qId of testRes.data.question_ids) {
        const qRes = await api.get(`/questions/${qId}`);
        questionsData.push(qRes.data);
      }
      setQuestions(questionsData);
      
      // Start timer
      const duration = testRes.data.config.duration * 60; // Convert to seconds
      setTimeRemaining(duration);
      
      timerRef.current = setInterval(() => {
        setTimeRemaining((prev) => {
          if (prev <= 1) {
            handleSubmit();
            return 0;
          }
          return prev - 1;
        });
      }, 1000);
      
      setLoading(false);
    } catch (error) {
      console.error('Error starting test:', error);
      navigate('/dashboard');
    }
  };

  const enterFullscreen = () => {
    const elem = document.documentElement;
    if (elem.requestFullscreen) {
      elem.requestFullscreen().catch(err => console.log('Fullscreen error:', err));
    }
  };

  const handleVisibilityChange = () => {
    if (document.hidden && test?.config?.proctoring_enabled) {
      logProctoringEvent('tab_switch');
    }
  };

  const handleContextMenu = (e) => {
    if (test?.config?.proctoring_enabled) {
      e.preventDefault();
      logProctoringEvent('context_menu');
    }
  };

  const handleCopy = (e) => {
    if (test?.config?.proctoring_enabled) {
      e.preventDefault();
      logProctoringEvent('copy_attempt');
    }
  };

  const handlePaste = (e) => {
    if (test?.config?.proctoring_enabled) {
      e.preventDefault();
      logProctoringEvent('paste_attempt');
    }
  };

  const logProctoringEvent = async (eventType) => {
    try {
      const response = await api.post('/proctoring/event', {
        attempt_id: attempt.id,
        event_type: eventType,
        meta: {},
      });
      
      if (response.data.terminated) {
        toast.error('Test terminated due to violations');
        navigate('/dashboard');
      } else {
        const newViolations = violations + 1;
        setViolations(newViolations);
        toast.warning(`Violation detected! ${newViolations}/${test.config.tab_switch_limit}`);
      }
    } catch (error) {
      console.error('Error logging proctoring event:', error);
    }
  };

  const handleAnswerChange = (answer) => {
    const question = questions[currentQuestion];
    setAnswers({
      ...answers,
      [question.id]: answer,
    });
  };

  const handleSubmit = async () => {
    if (timerRef.current) clearInterval(timerRef.current);
    
    const answersArray = questions.map(q => ({
      question_id: q.id,
      answer: answers[q.id] || '',
      time_spent: 0,
    }));

    try {
      await api.post('/attempts/submit', {
        attempt_id: attempt.id,
        answers: answersArray,
      });
      
      toast.success('Test submitted successfully');
      navigate(`/results/${attempt.id}`);
    } catch (error) {
      console.error('Error submitting test:', error);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center">
        <div className="spinner"></div>
      </div>
    );
  }

  const question = questions[currentQuestion];
  const progress = ((currentQuestion + 1) / questions.length) * 100;
  const minutes = Math.floor(timeRemaining / 60);
  const seconds = timeRemaining % 60;

  return (
    <div className="test-container" data-testid="test-container">
      {/* Header */}
      <div className="sticky top-0 bg-white border-b shadow-sm z-10">
        <div className="max-w-6xl mx-auto px-6 py-4">
          <div className="flex items-center justify-between">
            <div>
              <h1 className="text-xl font-bold text-gray-900" data-testid="test-title">{test.title}</h1>
              <p className="text-sm text-gray-600">
                Question {currentQuestion + 1} of {questions.length}
              </p>
            </div>
            <div className="flex items-center gap-6">
              {test.config.proctoring_enabled && (
                <div className="flex items-center text-sm">
                  <AlertTriangle className="w-4 h-4 text-orange-500 mr-1" />
                  <span data-testid="violations-count">Violations: {violations}/{test.config.tab_switch_limit}</span>
                </div>
              )}
              <div className={`flex items-center text-lg font-bold ${timeRemaining < 300 ? 'text-red-600 timer-warning' : 'text-gray-900'}`}>
                <Clock className="w-5 h-5 mr-2" />
                <span data-testid="timer">{String(minutes).padStart(2, '0')}:{String(seconds).padStart(2, '0')}</span>
              </div>
            </div>
          </div>
          <Progress value={progress} className="mt-3" />
        </div>
      </div>

      {/* Question Area */}
      <div className="max-w-4xl mx-auto px-6 py-8">
        <Card className="question-card" data-testid="question-card">
          <div className="flex items-center justify-between mb-4">
            <div className="flex items-center gap-2">
              <span className="px-3 py-1 bg-blue-100 text-blue-700 text-sm rounded-full font-medium">
                {question.question_type}
              </span>
              <span className="px-3 py-1 bg-gray-100 text-gray-700 text-sm rounded-full">
                {question.points} points
              </span>
            </div>
          </div>
          
          <h2 className="text-xl font-semibold text-gray-900 mb-6" data-testid="question-text">
            {question.question_text}
          </h2>

          {question.media_url && (
            <div className="mb-6">
              {question.media_type === 'image' && (
                <img src={question.media_url} alt="Question media" className="max-w-full rounded-lg" />
              )}
              {question.media_type === 'video' && (
                <video controls className="max-w-full rounded-lg">
                  <source src={question.media_url} />
                </video>
              )}
            </div>
          )}

          {/* Answer Options */}
          <div className="space-y-3">
            {['mcq_single', 'mcq_multiple', 'true_false'].includes(question.question_type) && question.choices && (
              question.choices.map((choice, idx) => (
                <div
                  key={idx}
                  onClick={() => handleAnswerChange(question.question_type === 'mcq_multiple' 
                    ? (answers[question.id]?.includes(idx) 
                      ? answers[question.id].filter(i => i !== idx) 
                      : [...(answers[question.id] || []), idx])
                    : idx
                  )}
                  className={`choice-item ${
                    question.question_type === 'mcq_multiple'
                      ? answers[question.id]?.includes(idx) ? 'selected' : ''
                      : answers[question.id] === idx ? 'selected' : ''
                  }`}
                  data-testid={`choice-${idx}`}
                >
                  <div className="flex items-center">
                    <span className="w-8 h-8 rounded-full border-2 border-gray-300 flex items-center justify-center mr-3 font-medium">
                      {String.fromCharCode(65 + idx)}
                    </span>
                    <span>{choice}</span>
                  </div>
                </div>
              ))
            )}

            {['fill_blank', 'short_answer'].includes(question.question_type) && (
              <textarea
                className="w-full p-4 border-2 border-gray-200 rounded-lg focus:border-blue-500 focus:outline-none"
                rows={4}
                placeholder="Type your answer here..."
                value={answers[question.id] || ''}
                onChange={(e) => handleAnswerChange(e.target.value)}
                data-testid="text-answer-input"
              />
            )}
          </div>
        </Card>

        {/* Navigation */}
        <div className="flex items-center justify-between mt-6">
          <Button
            variant="outline"
            onClick={() => setCurrentQuestion(Math.max(0, currentQuestion - 1))}
            disabled={currentQuestion === 0}
            data-testid="previous-button"
          >
            Previous
          </Button>
          
          <div className="flex gap-2">
            {currentQuestion < questions.length - 1 ? (
              <Button
                className="bg-blue-600 hover:bg-blue-700"
                onClick={() => setCurrentQuestion(currentQuestion + 1)}
                data-testid="next-button"
              >
                Next Question
              </Button>
            ) : (
              <Button
                className="bg-green-600 hover:bg-green-700"
                onClick={() => setShowSubmitDialog(true)}
                data-testid="submit-test-button"
              >
                Submit Test
              </Button>
            )}
          </div>
        </div>
      </div>

      <AlertDialog open={showSubmitDialog} onOpenChange={setShowSubmitDialog}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>Submit Test?</AlertDialogTitle>
            <AlertDialogDescription>
              Are you sure you want to submit? You have answered {Object.keys(answers).length} out of {questions.length} questions.
              This action cannot be undone.
            </AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Cancel</AlertDialogCancel>
            <AlertDialogAction onClick={handleSubmit} data-testid="confirm-submit-button">
              Submit Test
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}

export default TakeTest;
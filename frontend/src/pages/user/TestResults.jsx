import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import Layout from '../../components/Layout';
import { Card } from '../../components/ui/card';
import { Button } from '../../components/ui/button';
import { Progress } from '../../components/ui/progress';
import { CheckCircle, XCircle, Download } from 'lucide-react';
import { PieChart, Pie, Cell, ResponsiveContainer } from 'recharts';
import api from '../../lib/api';

function TestResults() {
  const { attemptId } = useParams();
  const navigate = useNavigate();
  const [attempt, setAttempt] = useState(null);
  const [test, setTest] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchResults();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [attemptId]);

  const fetchResults = async () => {
    try {
      const attemptRes = await api.get(`/attempts/${attemptId}`);
      setAttempt(attemptRes.data);

      const testRes = await api.get(`/tests/${attemptRes.data.test_id}`);
      setTest(testRes.data);

      const questionsData = [];
      for (const qId of testRes.data.question_ids) {
        const qRes = await api.get(`/questions/${qId}`);
        questionsData.push(qRes.data);
      }
      setQuestions(questionsData);
    } catch (error) {
      console.error('Error fetching results:', error);
    } finally {
      setLoading(false);
    }
  };

  const downloadPDF = async () => {
    try {
      const response = await api.get(`/export/attempt/${attemptId}/pdf`);
      const blob = new Blob([Buffer.from(response.data.data, 'base64')], { type: 'application/pdf' });
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = response.data.filename;
      a.click();
    } catch (error) {
      console.error('Error downloading PDF:', error);
    }
  };

  if (loading) {
    return (
      <Layout>
        <div className="flex items-center justify-center h-96">
          <div className="spinner"></div>
        </div>
      </Layout>
    );
  }

  const passed = attempt.percentage >= test.config.pass_percentage;
  const correctAnswers = attempt.answers?.filter(a => a.is_correct).length || 0;
  const totalQuestions = attempt.answers?.length || 0;

  const chartData = [
    { name: 'Correct', value: correctAnswers },
    { name: 'Incorrect', value: totalQuestions - correctAnswers },
  ];
  const COLORS = ['#10b981', '#ef4444'];

  return (
    <Layout>
      <div className="max-w-6xl mx-auto">
        <div className="mb-8">
          <Button
            variant="ghost"
            onClick={() => navigate('/dashboard')}
            className="mb-4"
            data-testid="back-button"
          >
            ← Back to Dashboard
          </Button>
          <h1 className="text-3xl font-bold text-gray-900 mb-2" data-testid="results-title">Test Results</h1>
          <p className="text-gray-600">{test?.title}</p>
        </div>

        {/* Score Overview */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
          <Card className="p-6 lg:col-span-2">
            <div className="text-center mb-6">
              <div className={`inline-flex items-center justify-center w-24 h-24 rounded-full mb-4 ${
                passed ? 'bg-green-100' : 'bg-red-100'
              }`}>
                {passed ? (
                  <CheckCircle className="w-12 h-12 text-green-600" />
                ) : (
                  <XCircle className="w-12 h-12 text-red-600" />
                )}
              </div>
              <h2 className="text-4xl font-bold mb-2" data-testid="score-percentage">
                {attempt.percentage.toFixed(1)}%
              </h2>
              <p className="text-lg text-gray-600 mb-4">
                {passed ? 'Congratulations! You passed!' : 'Keep practicing!'}
              </p>
              <div className="flex items-center justify-center gap-8 text-sm">
                <div>
                  <p className="text-gray-600">Score</p>
                  <p className="text-xl font-bold" data-testid="score-value">{attempt.score} / {test.total_points}</p>
                </div>
                <div>
                  <p className="text-gray-600">Correct</p>
                  <p className="text-xl font-bold" data-testid="correct-count">{correctAnswers} / {totalQuestions}</p>
                </div>
              </div>
            </div>
            <Progress value={attempt.percentage} className="h-3" />
          </Card>

          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">Performance</h3>
            <ResponsiveContainer width="100%" height={200}>
              <PieChart>
                <Pie
                  data={chartData}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={80}
                  paddingAngle={5}
                  dataKey="value"
                >
                  {chartData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                  ))}
                </Pie>
              </PieChart>
            </ResponsiveContainer>
            <div className="flex justify-center gap-4 mt-4">
              <div className="flex items-center">
                <div className="w-3 h-3 bg-green-500 rounded-full mr-2"></div>
                <span className="text-sm">Correct ({correctAnswers})</span>
              </div>
              <div className="flex items-center">
                <div className="w-3 h-3 bg-red-500 rounded-full mr-2"></div>
                <span className="text-sm">Incorrect ({totalQuestions - correctAnswers})</span>
              </div>
            </div>
          </Card>
        </div>

        {/* Action Buttons */}
        <div className="flex justify-end gap-3 mb-6">
          <Button
            variant="outline"
            onClick={downloadPDF}
            data-testid="download-pdf-button"
          >
            <Download className="w-4 h-4 mr-2" />
            Download Report
          </Button>
        </div>

        {/* Question-wise Analysis */}
        {test?.config?.show_results_immediately && (
          <div className="space-y-4">
            <h3 className="text-xl font-semibold mb-4">Question-wise Analysis</h3>
            {attempt.answers?.map((answer, index) => {
              const question = questions.find(q => q.id === answer.question_id);
              if (!question) return null;

              return (
                <Card key={index} className="p-6" data-testid={`answer-card-${index}`}>
                  <div className="flex items-start justify-between mb-4">
                    <div className="flex-1">
                      <div className="flex items-center gap-2 mb-2">
                        <span className="text-sm font-medium text-gray-500">Q{index + 1}</span>
                        {answer.is_correct ? (
                          <CheckCircle className="w-5 h-5 text-green-600" />
                        ) : (
                          <XCircle className="w-5 h-5 text-red-600" />
                        )}
                        <span className={`text-sm font-medium ${
                          answer.is_correct ? 'text-green-600' : 'text-red-600'
                        }`}>
                          {answer.is_correct ? 'Correct' : 'Incorrect'}
                        </span>
                      </div>
                      <p className="text-gray-900 font-medium mb-3">{question.question_text}</p>
                      
                      {question.choices && question.choices.length > 0 && (
                        <div className="space-y-2">
                          {question.choices.map((choice, idx) => {
                            const isUserAnswer = Array.isArray(answer.answer) 
                              ? answer.answer.includes(idx) 
                              : answer.answer === idx;
                            const isCorrectAnswer = Array.isArray(question.correct_answer)
                              ? question.correct_answer.includes(idx)
                              : question.correct_answer === idx || question.correct_answer === idx.toString();
                            
                            return (
                              <div
                                key={idx}
                                className={`p-3 rounded-lg border-2 ${
                                  isCorrectAnswer
                                    ? 'border-green-500 bg-green-50'
                                    : isUserAnswer
                                    ? 'border-red-500 bg-red-50'
                                    : 'border-gray-200'
                                }`}
                              >
                                <div className="flex items-center justify-between">
                                  <span>{choice}</span>
                                  {isCorrectAnswer && (
                                    <span className="text-xs text-green-600 font-medium">Correct Answer</span>
                                  )}
                                  {isUserAnswer && !isCorrectAnswer && (
                                    <span className="text-xs text-red-600 font-medium">Your Answer</span>
                                  )}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}

                      {question.explanation && (
                        <div className="mt-4 p-4 bg-blue-50 rounded-lg">
                          <p className="text-sm font-medium text-blue-900 mb-1">Explanation:</p>
                          <p className="text-sm text-blue-800">{question.explanation}</p>
                        </div>
                      )}
                    </div>
                    <div className="ml-4 text-right">
                      <p className="text-sm text-gray-600">Points</p>
                      <p className="text-lg font-bold">
                        <span className={answer.is_correct ? 'text-green-600' : 'text-red-600'}>
                          {answer.points_earned >= 0 ? '+' : ''}{answer.points_earned}
                        </span>
                        <span className="text-gray-400"> / {question.points}</span>
                      </p>
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>
        )}
      </div>
    </Layout>
  );
}

export default TestResults;
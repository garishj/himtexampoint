import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import Layout from '../../components/Layout';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Textarea } from '../../components/ui/textarea';
import { Card } from '../../components/ui/card';
import { Checkbox } from '../../components/ui/checkbox';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { ArrowLeft } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../lib/api';

function CreateTest() {
  const navigate = useNavigate();
  const [banks, setBanks] = useState([]);
  const [questions, setQuestions] = useState([]);
  const [formData, setFormData] = useState({
    title: '',
    description: '',
    config: {
      duration: 60,
      negative_marking: 0,
      attempts_allowed: 1,
      shuffle_questions: false,
      shuffle_choices: false,
      show_results_immediately: true,
      pass_percentage: 40,
      proctoring_enabled: true,
      tab_switch_limit: 3,
      require_fullscreen: true,
    },
    question_ids: [],
  });

  useEffect(() => {
    fetchBanks();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fetchBanks = async () => {
    try {
      const response = await api.get('/question-banks');
      setBanks(response.data);
    } catch (error) {
      console.error('Error fetching banks:', error);
    }
  };

  const fetchQuestions = async (bankId) => {
    try {
      const response = await api.get(`/questions/bank/${bankId}`);
      setQuestions(response.data);
    } catch (error) {
      console.error('Error fetching questions:', error);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (formData.question_ids.length === 0) {
      toast.error('Please select at least one question');
      return;
    }
    try {
      await api.post('/tests', formData);
      toast.success('Test created successfully');
      navigate('/admin/tests');
    } catch (error) {
      console.error('Error creating test:', error);
    }
  };

  const toggleQuestion = (questionId) => {
    const ids = formData.question_ids.includes(questionId)
      ? formData.question_ids.filter(id => id !== questionId)
      : [...formData.question_ids, questionId];
    setFormData({ ...formData, question_ids: ids });
  };

  return (
    <Layout>
      <div className="max-w-4xl mx-auto">
        <Button
          variant="ghost"
          onClick={() => navigate('/admin/tests')}
          className="mb-6"
          data-testid="back-button"
        >
          <ArrowLeft className="w-4 h-4 mr-2" />
          Back to Tests
        </Button>

        <h1 className="text-3xl font-bold text-gray-900 mb-8" data-testid="create-test-title">Create Test</h1>

        <form onSubmit={handleSubmit} className="space-y-6">
          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">Basic Information</h3>
            <div className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="title">Test Title *</Label>
                <Input
                  id="title"
                  data-testid="test-title-input"
                  value={formData.title}
                  onChange={(e) => setFormData({ ...formData, title: e.target.value })}
                  required
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="description">Description</Label>
                <Textarea
                  id="description"
                  data-testid="test-description-input"
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  rows={3}
                />
              </div>
            </div>
          </Card>

          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">Test Configuration</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="space-y-2">
                <Label htmlFor="duration">Duration (minutes) *</Label>
                <Input
                  id="duration"
                  data-testid="duration-input"
                  type="number"
                  min="1"
                  value={formData.config.duration}
                  onChange={(e) => setFormData({
                    ...formData,
                    config: { ...formData.config, duration: parseInt(e.target.value) }
                  })}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="attempts">Attempts Allowed *</Label>
                <Input
                  id="attempts"
                  data-testid="attempts-input"
                  type="number"
                  min="1"
                  value={formData.config.attempts_allowed}
                  onChange={(e) => setFormData({
                    ...formData,
                    config: { ...formData.config, attempts_allowed: parseInt(e.target.value) }
                  })}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="negative_marking">Negative Marking</Label>
                <Input
                  id="negative_marking"
                  data-testid="negative-marking-input"
                  type="number"
                  step="0.25"
                  min="0"
                  value={formData.config.negative_marking}
                  onChange={(e) => setFormData({
                    ...formData,
                    config: { ...formData.config, negative_marking: parseFloat(e.target.value) }
                  })}
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="pass_percentage">Pass Percentage</Label>
                <Input
                  id="pass_percentage"
                  data-testid="pass-percentage-input"
                  type="number"
                  min="0"
                  max="100"
                  value={formData.config.pass_percentage}
                  onChange={(e) => setFormData({
                    ...formData,
                    config: { ...formData.config, pass_percentage: parseFloat(e.target.value) }
                  })}
                />
              </div>
            </div>

            <div className="mt-6 space-y-3">
              <div className="flex items-center space-x-2">
                <Checkbox
                  id="shuffle_questions"
                  data-testid="shuffle-questions-checkbox"
                  checked={formData.config.shuffle_questions}
                  onCheckedChange={(checked) => setFormData({
                    ...formData,
                    config: { ...formData.config, shuffle_questions: checked }
                  })}
                />
                <Label htmlFor="shuffle_questions" className="cursor-pointer">Shuffle Questions</Label>
              </div>
              <div className="flex items-center space-x-2">
                <Checkbox
                  id="shuffle_choices"
                  data-testid="shuffle-choices-checkbox"
                  checked={formData.config.shuffle_choices}
                  onCheckedChange={(checked) => setFormData({
                    ...formData,
                    config: { ...formData.config, shuffle_choices: checked }
                  })}
                />
                <Label htmlFor="shuffle_choices" className="cursor-pointer">Shuffle Choices</Label>
              </div>
              <div className="flex items-center space-x-2">
                <Checkbox
                  id="show_results_immediately"
                  data-testid="show-results-checkbox"
                  checked={formData.config.show_results_immediately}
                  onCheckedChange={(checked) => setFormData({
                    ...formData,
                    config: { ...formData.config, show_results_immediately: checked }
                  })}
                />
                <Label htmlFor="show_results_immediately" className="cursor-pointer font-medium">Show Results to Users After Submission</Label>
              </div>
              <div className="flex items-center space-x-2">
                <Checkbox
                  id="proctoring_enabled"
                  data-testid="proctoring-enabled-checkbox"
                  checked={formData.config.proctoring_enabled}
                  onCheckedChange={(checked) => setFormData({
                    ...formData,
                    config: { ...formData.config, proctoring_enabled: checked }
                  })}
                />
                <Label htmlFor="proctoring_enabled" className="cursor-pointer">Enable Proctoring</Label>
              </div>
            </div>
          </Card>

          <Card className="p-6">
            <h3 className="text-lg font-semibold mb-4">Select Questions</h3>
            <div className="space-y-4">
              <div className="space-y-2">
                <Label>Select Question Bank</Label>
                <Select onValueChange={(value) => fetchQuestions(value)}>
                  <SelectTrigger data-testid="question-bank-select">
                    <SelectValue placeholder="Choose a question bank" />
                  </SelectTrigger>
                  <SelectContent>
                    {banks.map((bank) => (
                      <SelectItem key={bank.id} value={bank.id}>
                        {bank.title} ({bank.question_count} questions)
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              {questions.length > 0 && (
                <div className="space-y-2 max-h-96 overflow-y-auto">
                  <p className="text-sm text-gray-600 mb-2">
                    Selected: {formData.question_ids.length} questions
                  </p>
                  {questions.map((q, index) => (
                    <div key={q.id} className="flex items-start space-x-3 p-3 border rounded-lg" data-testid={`question-item-${index}`}>
                      <Checkbox
                        id={q.id}
                        checked={formData.question_ids.includes(q.id)}
                        onCheckedChange={() => toggleQuestion(q.id)}
                      />
                      <Label htmlFor={q.id} className="flex-1 cursor-pointer">
                        <p className="font-medium">{q.question_text}</p>
                        <div className="flex gap-2 mt-1">
                          <span className="text-xs px-2 py-1 bg-gray-100 rounded">{q.difficulty}</span>
                          <span className="text-xs px-2 py-1 bg-blue-100 rounded">{q.points} pts</span>
                        </div>
                      </Label>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </Card>

          <div className="flex justify-end gap-3">
            <Button type="button" variant="outline" onClick={() => navigate('/admin/tests')}>
              Cancel
            </Button>
            <Button type="submit" className="bg-blue-600 hover:bg-blue-700" data-testid="submit-test-button">
              Create Test
            </Button>
          </div>
        </form>
      </div>
    </Layout>
  );
}

export default CreateTest;
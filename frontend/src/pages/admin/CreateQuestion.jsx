import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import Layout from '../../components/Layout';
import { Button } from '../../components/ui/button';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { Textarea } from '../../components/ui/textarea';
import { Card } from '../../components/ui/card';
import { Plus, X, ArrowLeft } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../lib/api';

function CreateQuestion() {
  const navigate = useNavigate();
  const location = useLocation();
  const [banks, setBanks] = useState([]);
  const [formData, setFormData] = useState({
    bank_id: location.state?.bankId || '',
    question_type: 'mcq_single',
    question_text: '',
    choices: ['', '', '', ''],
    correct_answer: '',
    explanation: '',
    media_url: '',
    media_type: '',
    difficulty: 'medium',
    tags: '',
    points: 1,
  });

  const fetchBanks = async () => {
    try {
      const response = await api.get('/question-banks');
      setBanks(response.data);
    } catch (error) {
      console.error('Error fetching banks:', error);
    }
  };

  useEffect(() => {
    fetchBanks();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    try {
      const data = {
        ...formData,
        choices: formData.choices.filter(c => c.trim()),
        tags: formData.tags.split(',').map(t => t.trim()).filter(t => t),
      };
      await api.post('/questions', data);
      toast.success('Question created successfully');
      navigate(`/admin/question-banks/${formData.bank_id}`);
    } catch (error) {
      console.error('Error creating question:', error);
    }
  };

  const addChoice = () => {
    setFormData({ ...formData, choices: [...formData.choices, ''] });
  };

  const updateChoice = (index, value) => {
    const newChoices = [...formData.choices];
    newChoices[index] = value;
    setFormData({ ...formData, choices: newChoices });
  };

  const removeChoice = (index) => {
    const newChoices = formData.choices.filter((_, i) => i !== index);
    setFormData({ ...formData, choices: newChoices });
  };

  return (
    <Layout>
      <div className="max-w-4xl mx-auto">
        <Button
          variant="ghost"
          onClick={() => navigate(-1)}
          className="mb-6"
          data-testid="back-button"
        >
          <ArrowLeft className="w-4 h-4 mr-2" />
          Back
        </Button>

        <h1 className="text-3xl font-bold text-gray-900 mb-8" data-testid="create-question-title">Create Question</h1>

        <Card className="p-6">
          <form onSubmit={handleSubmit} className="space-y-6">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="space-y-2">
                <Label htmlFor="bank_id">Question Bank *</Label>
                <Select
                  value={formData.bank_id}
                  onValueChange={(value) => setFormData({ ...formData, bank_id: value })}
                >
                  <SelectTrigger data-testid="bank-select">
                    <SelectValue placeholder="Select a bank" />
                  </SelectTrigger>
                  <SelectContent>
                    {banks.map((bank) => (
                      <SelectItem key={bank.id} value={bank.id}>
                        {bank.title}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-2">
                <Label htmlFor="question_type">Question Type *</Label>
                <Select
                  value={formData.question_type}
                  onValueChange={(value) => setFormData({ ...formData, question_type: value })}
                >
                  <SelectTrigger data-testid="type-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="mcq_single">MCQ (Single Correct)</SelectItem>
                    <SelectItem value="mcq_multiple">MCQ (Multiple Correct)</SelectItem>
                    <SelectItem value="true_false">True/False</SelectItem>
                    <SelectItem value="fill_blank">Fill in the Blank</SelectItem>
                    <SelectItem value="short_answer">Short Answer</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>

            <div className="space-y-2">
              <Label htmlFor="question_text">Question Text *</Label>
              <Textarea
                id="question_text"
                data-testid="question-text-input"
                value={formData.question_text}
                onChange={(e) => setFormData({ ...formData, question_text: e.target.value })}
                rows={4}
                required
              />
            </div>

            {['mcq_single', 'mcq_multiple'].includes(formData.question_type) && (
              <div className="space-y-3">
                <Label>Choices *</Label>
                {formData.choices.map((choice, index) => (
                  <div key={index} className="flex gap-2">
                    <Input
                      value={choice}
                      onChange={(e) => updateChoice(index, e.target.value)}
                      placeholder={`Choice ${index + 1}`}
                      data-testid={`choice-input-${index}`}
                    />
                    {formData.choices.length > 2 && (
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        onClick={() => removeChoice(index)}
                      >
                        <X className="w-4 h-4" />
                      </Button>
                    )}
                  </div>
                ))}
                <Button type="button" variant="outline" onClick={addChoice} data-testid="add-choice-button">
                  <Plus className="w-4 h-4 mr-2" />
                  Add Choice
                </Button>
              </div>
            )}

            <div className="space-y-2">
              <Label htmlFor="correct_answer">Correct Answer *</Label>
              <Input
                id="correct_answer"
                data-testid="correct-answer-input"
                value={formData.correct_answer}
                onChange={(e) => setFormData({ ...formData, correct_answer: e.target.value })}
                placeholder="Enter correct answer or choice index (e.g., 0, 1, 2)"
                required
              />
            </div>

            <div className="space-y-2">
              <Label htmlFor="media_url">Question Image/Media (Optional)</Label>
              <Input
                id="media_url"
                type="file"
                accept="image/jpeg,image/png,image/jpg"
                data-testid="media-upload-input"
                onChange={async (e) => {
                  const file = e.target.files[0];
                  if (file) {
                    const formData = new FormData();
                    formData.append('file', file);
                    try {
                      const response = await api.post('/upload/image', formData, {
                        headers: { 'Content-Type': 'multipart/form-data' }
                      });
                      setFormData(prev => ({ ...prev, media_url: response.data.url, media_type: 'image' }));
                      toast.success('Image uploaded successfully');
                    } catch (error) {
                      toast.error('Failed to upload image');
                    }
                  }
                }}
              />
              {formData.media_url && (
                <div className="mt-2">
                  <img src={formData.media_url} alt="Question media" className="max-w-xs rounded border" />
                </div>
              )}
            </div>

            <div className="space-y-2">
              <Label htmlFor="explanation">Explanation</Label>
              <Textarea
                id="explanation"
                data-testid="explanation-input"
                value={formData.explanation}
                onChange={(e) => setFormData({ ...formData, explanation: e.target.value })}
                rows={3}
              />
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <div className="space-y-2">
                <Label htmlFor="difficulty">Difficulty</Label>
                <Select
                  value={formData.difficulty}
                  onValueChange={(value) => setFormData({ ...formData, difficulty: value })}
                >
                  <SelectTrigger data-testid="difficulty-select">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="easy">Easy</SelectItem>
                    <SelectItem value="medium">Medium</SelectItem>
                    <SelectItem value="hard">Hard</SelectItem>
                  </SelectContent>
                </Select>
              </div>

              <div className="space-y-2">
                <Label htmlFor="points">Points</Label>
                <Input
                  id="points"
                  data-testid="points-input"
                  type="number"
                  min="1"
                  value={formData.points}
                  onChange={(e) => setFormData({ ...formData, points: parseInt(e.target.value) })}
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="tags">Tags (comma-separated)</Label>
                <Input
                  id="tags"
                  data-testid="tags-input"
                  value={formData.tags}
                  onChange={(e) => setFormData({ ...formData, tags: e.target.value })}
                  placeholder="math, algebra"
                />
              </div>
            </div>

            <div className="flex justify-end gap-3">
              <Button type="button" variant="outline" onClick={() => navigate(-1)}>
                Cancel
              </Button>
              <Button type="submit" className="bg-blue-600 hover:bg-blue-700" data-testid="submit-question-button">
                Create Question
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </Layout>
  );
}

export default CreateQuestion;
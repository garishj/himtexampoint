import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import Layout from '../../components/Layout';
import { Button } from '../../components/ui/button';
import { Card } from '../../components/ui/card';
import { Badge } from '../../components/ui/badge';
import { Dialog, DialogContent, DialogHeader, DialogTitle } from '../../components/ui/dialog';
import { Input } from '../../components/ui/input';
import { Label } from '../../components/ui/label';
import { ArrowLeft, UserPlus, Download } from 'lucide-react';
import { toast } from 'sonner';
import api from '../../lib/api';

function TestDetail() {
  const { testId } = useParams();
  const navigate = useNavigate();
  const [test, setTest] = useState(null);
  const [users, setUsers] = useState([]);
  const [selectedUsers, setSelectedUsers] = useState([]);
  const [assignOpen, setAssignOpen] = useState(false);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    fetchTestDetails();
    fetchUsers();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [testId]);

  const fetchTestDetails = async () => {
    try {
      const response = await api.get(`/tests/${testId}`);
      setTest(response.data);
    } catch (error) {
      console.error('Error fetching test:', error);
    } finally {
      setLoading(false);
    }
  };

  const fetchUsers = async () => {
    try {
      const response = await api.get('/users');
      setUsers(response.data.filter(u => u.role === 'user'));
    } catch (error) {
      console.error('Error fetching users:', error);
    }
  };

  const handlePublish = async () => {
    try {
      await api.put(`/tests/${testId}/status`, null, { params: { status: 'published' } });
      toast.success('Test published successfully');
      fetchTestDetails();
    } catch (error) {
      console.error('Error publishing test:', error);
    }
  };

  const handleAssignUsers = async () => {
    if (selectedUsers.length === 0) {
      toast.error('Please select at least one user');
      return;
    }
    try {
      await api.post('/test-assignments', {
        test_id: testId,
        user_ids: selectedUsers,
      });
      toast.success('Test assigned successfully');
      setAssignOpen(false);
      setSelectedUsers([]);
    } catch (error) {
      console.error('Error assigning test:', error);
    }
  };

  const exportResults = async (format) => {
    try {
      const response = await api.get(`/export/test/${testId}/${format}`);
      const data = response.data;
      
      if (format === 'csv') {
        const blob = new Blob([data.data], { type: 'text/csv' });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = data.filename;
        a.click();
      } else if (format === 'excel') {
        const blob = new Blob([Buffer.from(data.data, 'base64')], { 
          type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' 
        });
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = data.filename;
        a.click();
      }
      toast.success('Export started');
    } catch (error) {
      console.error('Error exporting results:', error);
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

  return (
    <Layout>
      <div className="max-w-7xl mx-auto">
        <Button
          variant="ghost"
          onClick={() => navigate('/admin/tests')}
          className="mb-6"
          data-testid="back-button"
        >
          <ArrowLeft className="w-4 h-4 mr-2" />
          Back to Tests
        </Button>

        <div className="flex items-center justify-between mb-8">
          <div>
            <div className="flex items-center gap-3 mb-2">
              <h1 className="text-3xl font-bold text-gray-900" data-testid="test-title">{test?.title}</h1>
              <Badge variant={test?.status === 'published' ? 'success' : 'secondary'}>
                {test?.status}
              </Badge>
            </div>
            <p className="text-gray-600">{test?.description}</p>
          </div>
          <div className="flex gap-3">
            {test?.status === 'draft' && (
              <Button
                className="bg-green-600 hover:bg-green-700"
                onClick={handlePublish}
                data-testid="publish-button"
              >
                Publish Test
              </Button>
            )}
            <Button
              variant="outline"
              onClick={() => setAssignOpen(true)}
              data-testid="assign-button"
            >
              <UserPlus className="w-4 h-4 mr-2" />
              Assign Users
            </Button>
            <Button
              variant="outline"
              onClick={() => exportResults('csv')}
              data-testid="export-csv-button"
            >
              <Download className="w-4 h-4 mr-2" />
              Export CSV
            </Button>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
          <Card className="p-6">
            <p className="text-sm text-gray-600 mb-1">Duration</p>
            <p className="text-2xl font-bold text-gray-900">{test?.config?.duration} mins</p>
          </Card>
          <Card className="p-6">
            <p className="text-sm text-gray-600 mb-1">Questions</p>
            <p className="text-2xl font-bold text-gray-900">{test?.question_ids?.length || 0}</p>
          </Card>
          <Card className="p-6">
            <p className="text-sm text-gray-600 mb-1">Total Points</p>
            <p className="text-2xl font-bold text-gray-900">{test?.total_points || 0}</p>
          </Card>
        </div>

        <Card className="p-6">
          <h3 className="text-lg font-semibold mb-4">Configuration</h3>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <div>
              <span className="text-gray-600">Attempts Allowed:</span>
              <span className="ml-2 font-medium">{test?.config?.attempts_allowed}</span>
            </div>
            <div>
              <span className="text-gray-600">Pass Percentage:</span>
              <span className="ml-2 font-medium">{test?.config?.pass_percentage}%</span>
            </div>
            <div>
              <span className="text-gray-600">Negative Marking:</span>
              <span className="ml-2 font-medium">{test?.config?.negative_marking}</span>
            </div>
            <div>
              <span className="text-gray-600">Proctoring:</span>
              <span className="ml-2 font-medium">{test?.config?.proctoring_enabled ? 'Enabled' : 'Disabled'}</span>
            </div>
          </div>
        </Card>

        <Dialog open={assignOpen} onOpenChange={setAssignOpen}>
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Assign Test to Users</DialogTitle>
            </DialogHeader>
            <div className="space-y-4">
              <div className="max-h-96 overflow-y-auto space-y-2">
                {users.map((user) => (
                  <div key={user.id} className="flex items-center space-x-2">
                    <input
                      type="checkbox"
                      id={user.id}
                      checked={selectedUsers.includes(user.id)}
                      onChange={(e) => {
                        if (e.target.checked) {
                          setSelectedUsers([...selectedUsers, user.id]);
                        } else {
                          setSelectedUsers(selectedUsers.filter(id => id !== user.id));
                        }
                      }}
                      className="rounded"
                    />
                    <Label htmlFor={user.id} className="flex-1 cursor-pointer">
                      <p className="font-medium">{user.name}</p>
                      <p className="text-sm text-gray-500">{user.email}</p>
                    </Label>
                  </div>
                ))}
              </div>
              <Button onClick={handleAssignUsers} className="w-full" data-testid="confirm-assign-button">
                Assign ({selectedUsers.length} selected)
              </Button>
            </div>
          </DialogContent>
        </Dialog>
      </div>
    </Layout>
  );
}

export default TestDetail;
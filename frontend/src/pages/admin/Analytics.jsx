import React, { useState, useEffect } from 'react';
import Layout from '../../components/Layout';
import { Card } from '../../components/ui/card';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '../../components/ui/select';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, PieChart, Pie, Cell } from 'recharts';
import api from '../../lib/api';

const COLORS = ['#0ea5e9', '#3b82f6', '#6366f1', '#8b5cf6'];

function Analytics() {
  const [tests, setTests] = useState([]);
  const [selectedTest, setSelectedTest] = useState('');
  const [analytics, setAnalytics] = useState(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    fetchTests();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const fetchTests = async () => {
    try {
      const response = await api.get('/tests');
      setTests(response.data);
      if (response.data.length > 0) {
        setSelectedTest(response.data[0].id);
        fetchAnalytics(response.data[0].id);
      }
    } catch (error) {
      console.error('Error fetching tests:', error);
    }
  };

  const fetchAnalytics = async (testId) => {
    setLoading(true);
    try {
      const response = await api.get(`/analytics/test/${testId}`);
      setAnalytics(response.data);
    } catch (error) {
      console.error('Error fetching analytics:', error);
    } finally {
      setLoading(false);
    }
  };

  const handleTestChange = (testId) => {
    setSelectedTest(testId);
    fetchAnalytics(testId);
  };

  const scoreDistributionData = analytics?.score_distribution ? [
    { name: '0-25%', value: analytics.score_distribution['0-25'] },
    { name: '25-50%', value: analytics.score_distribution['25-50'] },
    { name: '50-75%', value: analytics.score_distribution['50-75'] },
    { name: '75-100%', value: analytics.score_distribution['75-100'] },
  ] : [];

  return (
    <Layout>
      <div className="max-w-7xl mx-auto">
        <div className="mb-8">
          <h1 className="text-3xl font-bold text-gray-900 mb-2" data-testid="analytics-title">Analytics</h1>
          <p className="text-gray-600">Test performance insights</p>
        </div>

        <Card className="p-6 mb-6">
          <div className="max-w-xs">
            <Select value={selectedTest} onValueChange={handleTestChange}>
              <SelectTrigger data-testid="test-select">
                <SelectValue placeholder="Select a test" />
              </SelectTrigger>
              <SelectContent>
                {tests.map((test) => (
                  <SelectItem key={test.id} value={test.id}>
                    {test.title}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </Card>

        {loading && (
          <div className="flex items-center justify-center h-96">
            <div className="spinner"></div>
          </div>
        )}

        {!loading && analytics && (
          <>
            <div className="grid grid-cols-1 md:grid-cols-4 gap-6 mb-8">
              <Card className="p-6">
                <p className="text-sm text-gray-600 mb-1">Total Attempts</p>
                <p className="text-3xl font-bold text-gray-900" data-testid="total-attempts">{analytics.total_attempts}</p>
              </Card>
              <Card className="p-6">
                <p className="text-sm text-gray-600 mb-1">Average Score</p>
                <p className="text-3xl font-bold text-gray-900" data-testid="average-score">{analytics.average_score?.toFixed(2)}</p>
              </Card>
              <Card className="p-6">
                <p className="text-sm text-gray-600 mb-1">Pass Rate</p>
                <p className="text-3xl font-bold text-gray-900" data-testid="pass-rate">{analytics.pass_rate?.toFixed(1)}%</p>
              </Card>
              <Card className="p-6">
                <p className="text-sm text-gray-600 mb-1">Highest Score</p>
                <p className="text-3xl font-bold text-gray-900" data-testid="highest-score">{analytics.highest_score}</p>
              </Card>
            </div>

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <Card className="p-6">
                <h3 className="text-lg font-semibold mb-4">Score Distribution</h3>
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={scoreDistributionData}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="name" />
                    <YAxis />
                    <Tooltip />
                    <Bar dataKey="value" fill="#3b82f6" />
                  </BarChart>
                </ResponsiveContainer>
              </Card>

              <Card className="p-6">
                <h3 className="text-lg font-semibold mb-4">Performance Overview</h3>
                <ResponsiveContainer width="100%" height={300}>
                  <PieChart>
                    <Pie
                      data={scoreDistributionData}
                      cx="50%"
                      cy="50%"
                      labelLine={false}
                      label={({ name, value }) => `${name}: ${value}`}
                      outerRadius={80}
                      fill="#8884d8"
                      dataKey="value"
                    >
                      {scoreDistributionData.map((entry, index) => (
                        <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip />
                  </PieChart>
                </ResponsiveContainer>
              </Card>
            </div>
          </>
        )}

        {!loading && (!analytics || analytics.total_attempts === 0) && (
          <Card className="p-12 text-center">
            <p className="text-gray-500">No data available for this test yet</p>
          </Card>
        )}
      </div>
    </Layout>
  );
}

export default Analytics;
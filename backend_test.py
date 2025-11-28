#!/usr/bin/env python3

import requests
import sys
import json
import io
import pandas as pd
from datetime import datetime

class MCQTestPlatformTester:
    def __init__(self, base_url="https://testmastery.preview.emergentagent.com"):
        self.base_url = base_url
        self.admin_token = None
        self.user_token = None
        self.admin_user = None
        self.test_user = None
        self.tests_run = 0
        self.tests_passed = 0
        self.created_resources = {
            'users': [],
            'question_banks': [],
            'questions': [],
            'tests': [],
            'attempts': []
        }

    def run_test(self, name, method, endpoint, expected_status, data=None, headers=None, files=None):
        """Run a single API test"""
        url = f"{self.base_url}/api/{endpoint}"
        test_headers = {'Content-Type': 'application/json'}
        if headers:
            test_headers.update(headers)

        self.tests_run += 1
        print(f"\n🔍 Testing {name}...")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=test_headers)
            elif method == 'POST':
                if files:
                    # Remove Content-Type for file uploads
                    test_headers.pop('Content-Type', None)
                    response = requests.post(url, data=data, files=files, headers=test_headers)
                else:
                    response = requests.post(url, json=data, headers=test_headers)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=test_headers)
            elif method == 'DELETE':
                response = requests.delete(url, headers=test_headers)

            success = response.status_code == expected_status
            if success:
                self.tests_passed += 1
                print(f"✅ Passed - Status: {response.status_code}")
                try:
                    return success, response.json() if response.content else {}
                except:
                    return success, {}
            else:
                print(f"❌ Failed - Expected {expected_status}, got {response.status_code}")
                try:
                    error_detail = response.json()
                    print(f"   Error: {error_detail}")
                except:
                    print(f"   Response: {response.text}")
                return False, {}

        except Exception as e:
            print(f"❌ Failed - Error: {str(e)}")
            return False, {}

    def test_user_registration(self):
        """Test user registration for both admin and regular user"""
        print("\n" + "="*50)
        print("TESTING USER REGISTRATION & AUTHENTICATION")
        print("="*50)
        
        # Register admin user
        admin_data = {
            "name": f"Admin User {datetime.now().strftime('%H%M%S')}",
            "email": f"admin_{datetime.now().strftime('%H%M%S')}@test.com",
            "password": "AdminPass123!",
            "role": "admin"
        }
        
        success, response = self.run_test(
            "Admin Registration",
            "POST",
            "auth/register",
            200,
            data=admin_data
        )
        
        if success and 'token' in response:
            self.admin_token = response['token']
            self.admin_user = response['user']
            self.created_resources['users'].append(self.admin_user['id'])
            print(f"   Admin ID: {self.admin_user['id']}")
        
        # Register regular user
        user_data = {
            "name": f"Test User {datetime.now().strftime('%H%M%S')}",
            "email": f"user_{datetime.now().strftime('%H%M%S')}@test.com",
            "password": "UserPass123!",
            "role": "user"
        }
        
        success, response = self.run_test(
            "User Registration",
            "POST",
            "auth/register",
            200,
            data=user_data
        )
        
        if success and 'token' in response:
            self.user_token = response['token']
            self.test_user = response['user']
            self.created_resources['users'].append(self.test_user['id'])
            print(f"   User ID: {self.test_user['id']}")

    def test_authentication(self):
        """Test login functionality"""
        if not self.admin_user:
            print("❌ Cannot test login - no admin user created")
            return
            
        login_data = {
            "email": self.admin_user['email'],
            "password": "AdminPass123!"
        }
        
        success, response = self.run_test(
            "Admin Login",
            "POST",
            "auth/login",
            200,
            data=login_data
        )
        
        # Test get current user
        if self.admin_token:
            success, response = self.run_test(
                "Get Current User",
                "GET",
                "auth/me",
                200,
                headers={'Authorization': f'Bearer {self.admin_token}'}
            )

    def test_question_bank_management(self):
        """Test question bank CRUD operations"""
        print("\n" + "="*50)
        print("TESTING QUESTION BANK MANAGEMENT")
        print("="*50)
        
        if not self.admin_token:
            print("❌ Cannot test question banks - no admin token")
            return
            
        headers = {'Authorization': f'Bearer {self.admin_token}'}
        
        # Create question bank
        bank_data = {
            "title": f"Test Bank {datetime.now().strftime('%H%M%S')}",
            "subject": "Mathematics",
            "tags": ["algebra", "basic"],
            "description": "Test question bank for automated testing"
        }
        
        success, response = self.run_test(
            "Create Question Bank",
            "POST",
            "question-banks",
            200,
            data=bank_data,
            headers=headers
        )
        
        bank_id = None
        if success and 'id' in response:
            bank_id = response['id']
            self.created_resources['question_banks'].append(bank_id)
            print(f"   Bank ID: {bank_id}")
        
        # Get question banks
        success, response = self.run_test(
            "Get Question Banks",
            "GET",
            "question-banks",
            200,
            headers=headers
        )
        
        # Get specific question bank
        if bank_id:
            success, response = self.run_test(
                "Get Specific Question Bank",
                "GET",
                f"question-banks/{bank_id}",
                200,
                headers=headers
            )
        
        return bank_id

    def test_question_management(self, bank_id):
        """Test question CRUD operations"""
        print("\n" + "="*50)
        print("TESTING QUESTION MANAGEMENT")
        print("="*50)
        
        if not self.admin_token or not bank_id:
            print("❌ Cannot test questions - no admin token or bank ID")
            return []
            
        headers = {'Authorization': f'Bearer {self.admin_token}'}
        question_ids = []
        
        # Create different types of questions
        questions = [
            {
                "bank_id": bank_id,
                "question_type": "mcq_single",
                "question_text": "What is 2 + 2?",
                "choices": ["3", "4", "5", "6"],
                "correct_answer": "1",
                "explanation": "Basic addition: 2 + 2 = 4",
                "difficulty": "easy",
                "tags": ["arithmetic"],
                "points": 1
            },
            {
                "bank_id": bank_id,
                "question_type": "mcq_multiple",
                "question_text": "Which of the following are prime numbers?",
                "choices": ["2", "3", "4", "5"],
                "correct_answer": ["0", "1", "3"],
                "explanation": "2, 3, and 5 are prime numbers",
                "difficulty": "medium",
                "tags": ["prime", "numbers"],
                "points": 2
            },
            {
                "bank_id": bank_id,
                "question_type": "true_false",
                "question_text": "The square root of 16 is 4.",
                "choices": ["True", "False"],
                "correct_answer": "0",
                "explanation": "√16 = 4 is correct",
                "difficulty": "easy",
                "tags": ["square_root"],
                "points": 1
            },
            {
                "bank_id": bank_id,
                "question_type": "fill_blank",
                "question_text": "The capital of France is ____.",
                "choices": [],
                "correct_answer": "Paris",
                "explanation": "Paris is the capital city of France",
                "difficulty": "easy",
                "tags": ["geography"],
                "points": 1
            }
        ]
        
        for i, question_data in enumerate(questions):
            success, response = self.run_test(
                f"Create Question {i+1} ({question_data['question_type']})",
                "POST",
                "questions",
                200,
                data=question_data,
                headers=headers
            )
            
            if success and 'id' in response:
                question_id = response['id']
                question_ids.append(question_id)
                self.created_resources['questions'].append(question_id)
                print(f"   Question ID: {question_id}")
        
        # Get questions by bank
        success, response = self.run_test(
            "Get Questions by Bank",
            "GET",
            f"questions/bank/{bank_id}",
            200,
            headers=headers
        )
        
        # Test bulk upload
        self.test_bulk_question_upload(bank_id, headers)
        
        return question_ids

    def test_bulk_question_upload(self, bank_id, headers):
        """Test bulk question upload via CSV"""
        print("\n📁 Testing Bulk Question Upload...")
        
        # Create sample CSV data
        csv_data = """question_type,question_text,choices,correct_answer,explanation,difficulty,tags,points
mcq_single,"What is 3 + 3?","5|6|7|8",1,"Basic addition",easy,"arithmetic",1
true_false,"10 is an even number","True|False",0,"10 is divisible by 2",easy,"numbers",1
fill_blank,"The largest planet is ____","",Jupiter,"Jupiter is the largest planet",medium,"astronomy",2"""
        
        # Create a file-like object
        csv_file = io.StringIO(csv_data)
        files = {'file': ('test_questions.csv', csv_file.getvalue(), 'text/csv')}
        data = {'bank_id': bank_id}
        
        # Remove authorization from headers for file upload and add it separately
        auth_header = headers.get('Authorization')
        upload_headers = {'Authorization': auth_header} if auth_header else {}
        
        success, response = self.run_test(
            "Bulk Upload Questions",
            "POST",
            "questions/bulk-upload",
            200,
            data=data,
            headers=upload_headers,
            files=files
        )

    def test_test_management(self, question_ids):
        """Test test creation and management"""
        print("\n" + "="*50)
        print("TESTING TEST MANAGEMENT")
        print("="*50)
        
        if not self.admin_token or not question_ids:
            print("❌ Cannot test tests - no admin token or question IDs")
            return None
            
        headers = {'Authorization': f'Bearer {self.admin_token}'}
        
        # Create test
        test_data = {
            "title": f"Test Assessment {datetime.now().strftime('%H%M%S')}",
            "description": "Automated test for testing platform",
            "config": {
                "duration": 30,
                "negative_marking": 0.25,
                "attempts_allowed": 2,
                "shuffle_questions": True,
                "shuffle_choices": True,
                "show_results_immediately": True,
                "pass_percentage": 60.0,
                "proctoring_enabled": True,
                "tab_switch_limit": 3,
                "require_fullscreen": True
            },
            "question_ids": question_ids[:3]  # Use first 3 questions
        }
        
        success, response = self.run_test(
            "Create Test",
            "POST",
            "tests",
            200,
            data=test_data,
            headers=headers
        )
        
        test_id = None
        if success and 'id' in response:
            test_id = response['id']
            self.created_resources['tests'].append(test_id)
            print(f"   Test ID: {test_id}")
        
        # Get tests
        success, response = self.run_test(
            "Get Tests (Admin)",
            "GET",
            "tests",
            200,
            headers=headers
        )
        
        # Publish test
        if test_id:
            success, response = self.run_test(
                "Publish Test",
                "PUT",
                f"tests/{test_id}/status?status=published",
                200,
                headers=headers
            )
        
        return test_id

    def test_test_assignment(self, test_id):
        """Test test assignment to users"""
        print("\n" + "="*50)
        print("TESTING TEST ASSIGNMENT")
        print("="*50)
        
        if not self.admin_token or not test_id or not self.test_user:
            print("❌ Cannot test assignment - missing requirements")
            return
            
        headers = {'Authorization': f'Bearer {self.admin_token}'}
        
        # Assign test to user
        assignment_data = {
            "test_id": test_id,
            "user_ids": [self.test_user['id']]
        }
        
        success, response = self.run_test(
            "Assign Test to User",
            "POST",
            "test-assignments",
            200,
            data=assignment_data,
            headers=headers
        )
        
        # Get test assignments
        success, response = self.run_test(
            "Get Test Assignments",
            "GET",
            f"test-assignments/test/{test_id}",
            200,
            headers=headers
        )

    def test_user_test_flow(self, test_id):
        """Test user taking a test"""
        print("\n" + "="*50)
        print("TESTING USER TEST TAKING FLOW")
        print("="*50)
        
        if not self.user_token or not test_id:
            print("❌ Cannot test user flow - no user token or test ID")
            return
            
        headers = {'Authorization': f'Bearer {self.user_token}'}
        
        # Get tests as user
        success, response = self.run_test(
            "Get Tests (User)",
            "GET",
            "tests",
            200,
            headers=headers
        )
        
        # Start test attempt
        attempt_data = {"test_id": test_id}
        success, response = self.run_test(
            "Start Test Attempt",
            "POST",
            "attempts/start",
            200,
            data=attempt_data,
            headers=headers
        )
        
        attempt_id = None
        if success and 'id' in response:
            attempt_id = response['id']
            self.created_resources['attempts'].append(attempt_id)
            print(f"   Attempt ID: {attempt_id}")
        
        # Get attempt details
        if attempt_id:
            success, response = self.run_test(
                "Get Attempt Details",
                "GET",
                f"attempts/{attempt_id}",
                200,
                headers=headers
            )
        
        # Submit test answers (get actual question IDs from test)
        if attempt_id:
            # Get test details to get question IDs
            test_response = requests.get(f"{self.base_url}/api/tests/{test_id}", headers=headers)
            if test_response.status_code == 200:
                test_data = test_response.json()
                question_ids_from_test = test_data.get('question_ids', [])[:3]  # Use first 3
                
                answers_data = {
                    "attempt_id": attempt_id,
                    "answers": [
                        {"question_id": question_ids_from_test[0] if len(question_ids_from_test) > 0 else "dummy", "answer": "1", "time_spent": 30},
                        {"question_id": question_ids_from_test[1] if len(question_ids_from_test) > 1 else "dummy", "answer": ["0", "1"], "time_spent": 45},
                        {"question_id": question_ids_from_test[2] if len(question_ids_from_test) > 2 else "dummy", "answer": "0", "time_spent": 20}
                    ]
                }
            else:
                answers_data = {
                    "attempt_id": attempt_id,
                    "answers": []
                }
            
            success, response = self.run_test(
                "Submit Test Answers",
                "POST",
                "attempts/submit",
                200,
                data=answers_data,
                headers=headers
            )
        
        return attempt_id

    def test_proctoring_features(self, attempt_id):
        """Test proctoring event logging"""
        print("\n" + "="*50)
        print("TESTING PROCTORING FEATURES")
        print("="*50)
        
        if not self.user_token or not attempt_id:
            print("❌ Cannot test proctoring - no user token or attempt ID")
            return
            
        headers = {'Authorization': f'Bearer {self.user_token}'}
        
        # Log proctoring events
        events = [
            {"attempt_id": attempt_id, "event_type": "tab_switch", "meta": {}},
            {"attempt_id": attempt_id, "event_type": "fullscreen_exit", "meta": {}},
            {"attempt_id": attempt_id, "event_type": "copy_attempt", "meta": {}}
        ]
        
        for event in events:
            success, response = self.run_test(
                f"Log Proctoring Event ({event['event_type']})",
                "POST",
                "proctoring/event",
                200,
                data=event,
                headers=headers
            )

    def test_analytics_and_export(self, test_id, attempt_id):
        """Test analytics and export functionality"""
        print("\n" + "="*50)
        print("TESTING ANALYTICS & EXPORT")
        print("="*50)
        
        if not self.admin_token or not test_id:
            print("❌ Cannot test analytics - no admin token or test ID")
            return
            
        headers = {'Authorization': f'Bearer {self.admin_token}'}
        
        # Get test analytics
        success, response = self.run_test(
            "Get Test Analytics",
            "GET",
            f"analytics/test/{test_id}",
            200,
            headers=headers
        )
        
        # Export test results (CSV)
        success, response = self.run_test(
            "Export Test Results (CSV)",
            "GET",
            f"export/test/{test_id}/csv",
            200,
            headers=headers
        )
        
        # Export test results (Excel)
        success, response = self.run_test(
            "Export Test Results (Excel)",
            "GET",
            f"export/test/{test_id}/excel",
            200,
            headers=headers
        )
        
        # Export attempt report (PDF)
        if attempt_id:
            success, response = self.run_test(
                "Export Attempt Report (PDF)",
                "GET",
                f"export/attempt/{attempt_id}/pdf",
                200,
                headers=headers
            )

    def test_user_management(self):
        """Test user management features"""
        print("\n" + "="*50)
        print("TESTING USER MANAGEMENT")
        print("="*50)
        
        if not self.admin_token:
            print("❌ Cannot test user management - no admin token")
            return
            
        headers = {'Authorization': f'Bearer {self.admin_token}'}
        
        # Get all users
        success, response = self.run_test(
            "Get All Users",
            "GET",
            "users",
            200,
            headers=headers
        )
        
        # Update user status
        if self.test_user:
            success, response = self.run_test(
                "Update User Status",
                "PUT",
                f"users/{self.test_user['id']}/status?status=suspended",
                200,
                headers=headers
            )

    def test_audit_logs(self):
        """Test audit log functionality"""
        print("\n" + "="*50)
        print("TESTING AUDIT LOGS")
        print("="*50)
        
        if not self.admin_token:
            print("❌ Cannot test audit logs - no admin token")
            return
            
        headers = {'Authorization': f'Bearer {self.admin_token}'}
        
        # Get audit logs
        success, response = self.run_test(
            "Get Audit Logs",
            "GET",
            "audit-logs",
            200,
            headers=headers
        )

    def run_all_tests(self):
        """Run all backend tests"""
        print("🚀 Starting MCQ Test Platform Backend Testing")
        print(f"📍 Base URL: {self.base_url}")
        print("="*70)
        
        try:
            # Core authentication tests
            self.test_user_registration()
            self.test_authentication()
            
            # Question bank and question management
            bank_id = self.test_question_bank_management()
            question_ids = self.test_question_management(bank_id) if bank_id else []
            
            # Test management and assignment
            test_id = self.test_test_management(question_ids) if question_ids else None
            if test_id:
                self.test_test_assignment(test_id)
            
            # User test taking flow
            attempt_id = self.test_user_test_flow(test_id) if test_id else None
            
            # Proctoring features
            if attempt_id:
                self.test_proctoring_features(attempt_id)
            
            # Analytics and export
            if test_id:
                self.test_analytics_and_export(test_id, attempt_id)
            
            # User management
            self.test_user_management()
            
            # Audit logs
            self.test_audit_logs()
            
        except Exception as e:
            print(f"\n💥 Unexpected error during testing: {str(e)}")
        
        # Print final results
        print("\n" + "="*70)
        print("📊 FINAL TEST RESULTS")
        print("="*70)
        print(f"✅ Tests passed: {self.tests_passed}")
        print(f"❌ Tests failed: {self.tests_run - self.tests_passed}")
        print(f"📈 Success rate: {(self.tests_passed/self.tests_run*100):.1f}%" if self.tests_run > 0 else "No tests run")
        
        # Print created resources for cleanup reference
        print(f"\n📋 Created Resources:")
        for resource_type, ids in self.created_resources.items():
            if ids:
                print(f"   {resource_type}: {len(ids)} items")
        
        return self.tests_passed == self.tests_run

def main():
    """Main test execution"""
    tester = MCQTestPlatformTester()
    success = tester.run_all_tests()
    return 0 if success else 1

if __name__ == "__main__":
    sys.exit(main())
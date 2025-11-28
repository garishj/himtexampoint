from fastapi import FastAPI, APIRouter, HTTPException, Depends, UploadFile, File, Form, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
import json
from fastapi_mail import FastMail, MessageSchema, ConnectionConfig, MessageType
from jinja2 import Environment, FileSystemLoader
from pydantic import BaseModel, Field, ConfigDict, EmailStr
from typing import List, Optional, Dict, Any
import uuid
from datetime import datetime, timezone, timedelta
import jwt
from passlib.context import CryptContext
import pandas as pd
import io
import base64
from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
from reportlab.lib.units import inch
import xlsxwriter
import random

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# Email configuration
conf = ConnectionConfig(
    MAIL_USERNAME=os.environ.get("MAIL_USERNAME", ""),
    MAIL_PASSWORD=os.environ.get("MAIL_PASSWORD", ""),
    MAIL_FROM=os.environ.get("MAIL_FROM", ""),
    MAIL_PORT=int(os.environ.get("MAIL_PORT", 587)),
    MAIL_SERVER=os.environ.get("MAIL_SERVER", "smtp.gmail.com"),
    MAIL_FROM_NAME=os.environ.get("MAIL_FROM_NAME", "HIMT ExamPoint"),
    MAIL_STARTTLS=os.environ.get("MAIL_STARTTLS", "True") == "True",
    MAIL_SSL_TLS=os.environ.get("MAIL_SSL_TLS", "False") == "True",
    USE_CREDENTIALS=True,
    VALIDATE_CERTS=True,
    TEMPLATE_FOLDER=Path(__file__).parent / 'templates'
)

fastmail = FastMail(conf)

# Jinja2 environment for email templates
jinja_env = Environment(loader=FileSystemLoader(str(ROOT_DIR / 'templates')))

# Create the main app
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Security
security = HTTPBearer()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
SECRET_KEY = os.environ.get("JWT_SECRET", "your-secret-key-change-in-production")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7 days

# Helper functions
def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.now(timezone.utc) + expires_delta
    else:
        expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise HTTPException(status_code=401, detail="Invalid authentication credentials")
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    user = await db.users.find_one({"id": user_id}, {"_id": 0})
    if user is None:
        raise HTTPException(status_code=401, detail="User not found")
    return user

async def require_admin(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") not in ["admin", "super_admin"]:
        raise HTTPException(status_code=403, detail="Admin access required")
    return current_user

async def require_super_admin(current_user: dict = Depends(get_current_user)):
    if current_user.get("role") != "super_admin":
        raise HTTPException(status_code=403, detail="Super admin access required")
    return current_user

# Email helper function
async def send_welcome_email(name: str, email: str, password: str, role: str):
    try:
        # Prepare template data
        role_display = "Administrator" if role == "admin" else "Super Administrator" if role == "super_admin" else "Test User"
        login_url = "https://testmastery.preview.emergentagent.com/login"
        
        template = jinja_env.get_template('welcome_email.html')
        html_content = template.render(
            name=name,
            email=email,
            password=password,
            role_display=role_display,
            login_url=login_url
        )
        
        message = MessageSchema(
            subject=f"Welcome to HIMT ExamPoint - Your Account Details",
            recipients=[email],
            body=html_content,
            subtype=MessageType.html
        )
        
        await fastmail.send_message(message)
        logger.info(f"Welcome email sent to {email}")
        return True
    except Exception as e:
        logger.error(f"Failed to send email to {email}: {str(e)}")
        return False

# Models
class UserRole(str):
    SUPER_ADMIN = "super_admin"
    ADMIN = "admin"
    USER = "user"

class UserCreate(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str = "user"
    test_ids: Optional[List[str]] = []

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    name: str
    email: EmailStr
    role: str
    status: str = "active"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class QuestionBankCreate(BaseModel):
    title: str
    subject: str
    tags: List[str] = []
    description: Optional[str] = None

class QuestionBank(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    subject: str
    tags: List[str] = []
    description: Optional[str] = None
    created_by: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    question_count: int = 0

class QuestionCreate(BaseModel):
    bank_id: str
    question_type: str  # mcq_single, mcq_multiple, true_false, pictorial, match_following, fill_blank, short_answer
    question_text: str
    choices: Optional[List[str]] = []
    correct_answer: Any
    explanation: Optional[str] = None
    media_url: Optional[str] = None
    media_type: Optional[str] = None  # image, audio, video
    difficulty: str = "medium"  # easy, medium, hard
    tags: List[str] = []
    points: int = 1

class Question(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    bank_id: str
    question_type: str
    question_text: str
    choices: Optional[List[str]] = []
    correct_answer: Any
    explanation: Optional[str] = None
    media_url: Optional[str] = None
    media_type: Optional[str] = None
    difficulty: str
    tags: List[str]
    points: int
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class TestConfig(BaseModel):
    duration: int  # in minutes
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    negative_marking: float = 0
    attempts_allowed: int = 1
    shuffle_questions: bool = False
    shuffle_choices: bool = False
    show_results_immediately: bool = False
    pass_percentage: float = 40.0
    proctoring_enabled: bool = True
    tab_switch_limit: int = 3
    require_fullscreen: bool = True

class TestCreate(BaseModel):
    title: str
    description: Optional[str] = None
    config: TestConfig
    question_ids: Optional[List[str]] = []  # Explicit question selection
    random_selection: Optional[Dict[str, Any]] = None  # {bank_id, count, tags, difficulty}

class Test(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    title: str
    description: Optional[str] = None
    config: TestConfig
    question_ids: List[str] = []
    created_by: str
    status: str = "draft"  # draft, published, archived
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    total_points: int = 0

class TestAssignment(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    test_id: str
    user_ids: List[str] = []
    assigned_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

class AttemptCreate(BaseModel):
    test_id: str

class Answer(BaseModel):
    question_id: str
    answer: Any
    time_spent: int  # seconds

class SubmitAnswers(BaseModel):
    attempt_id: str
    answers: List[Answer]

class ProctoringEvent(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    attempt_id: str
    event_type: str  # tab_switch, fullscreen_exit, copy_attempt, paste_attempt, context_menu
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    meta: Optional[Dict[str, Any]] = {}

class Attempt(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    test_id: str
    user_id: str
    status: str = "in_progress"  # in_progress, completed, terminated
    start_time: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    end_time: Optional[str] = None
    score: float = 0
    percentage: float = 0
    answers: List[Dict[str, Any]] = []
    proctoring_violations: int = 0
    proctoring_events: List[str] = []  # event IDs

class AuditLog(BaseModel):
    model_config = ConfigDict(extra="ignore")
    id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    entity: str
    action: str
    user_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    meta: Optional[Dict[str, Any]] = {}

# API Routes

# Initialize super admin on startup
@app.on_event("startup")
async def create_super_admin():
    # Check if super admin exists
    super_admin = await db.users.find_one({"email": "himtexams@himt.com"}, {"_id": 0})
    if not super_admin:
        super_admin_user = User(
            name="HIMT Super Admin",
            email="himtexams@himt.com",
            role="super_admin"
        )
        user_dict = super_admin_user.model_dump()
        user_dict["password"] = hash_password("himt1234")
        await db.users.insert_one(user_dict)
        logger.info("Super admin created successfully")

# Auth Routes
@api_router.post("/auth/login")
async def login(credentials: UserLogin):
    user = await db.users.find_one({"email": credentials.email}, {"_id": 0})
    if not user or not verify_password(credentials.password, user.get("password", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    
    if user.get("status") != "active":
        raise HTTPException(status_code=403, detail="Account is suspended")
    
    # Create audit log
    audit = AuditLog(entity="user", action="login", user_id=user["id"])
    await db.audit_logs.insert_one(audit.model_dump())
    
    token = create_access_token(data={"sub": user["id"]})
    user.pop("password", None)
    return {"user": user, "token": token}

@api_router.get("/auth/me")
async def get_me(current_user: dict = Depends(get_current_user)):
    current_user.pop("password", None)
    return current_user

# User Management Routes (Admin only)
@api_router.post("/users/create")
async def create_user(user_data: UserCreate, current_user: dict = Depends(require_admin)):
    # Super admin can create admin and users, admin can only create users
    if user_data.role == "admin" and current_user.get("role") != "super_admin":
        raise HTTPException(status_code=403, detail="Only super admin can create admin users")
    
    if user_data.role == "super_admin":
        raise HTTPException(status_code=403, detail="Cannot create super admin")
    
    # Check if user exists
    existing = await db.users.find_one({"email": user_data.email}, {"_id": 0})
    if existing:
        raise HTTPException(status_code=400, detail="Email already registered")
    
    # Create user
    user = User(
        name=user_data.name,
        email=user_data.email,
        role=user_data.role
    )
    
    user_dict = user.model_dump()
    user_dict["password"] = hash_password(user_data.password)
    
    await db.users.insert_one(user_dict)
    
    # Assign tests if provided
    if user_data.test_ids:
        for test_id in user_data.test_ids:
            assignment = await db.test_assignments.find_one({"test_id": test_id}, {"_id": 0})
            if assignment:
                await db.test_assignments.update_one(
                    {"test_id": test_id},
                    {"$addToSet": {"user_ids": user.id}}
                )
            else:
                await db.test_assignments.insert_one({
                    "id": str(uuid.uuid4()),
                    "test_id": test_id,
                    "user_ids": [user.id],
                    "assigned_at": datetime.now(timezone.utc).isoformat()
                })
    
    # Create audit log
    audit = AuditLog(entity="user", action="create", user_id=current_user["id"],
                     meta={"created_user_id": user.id, "role": user_data.role})
    await db.audit_logs.insert_one(audit.model_dump())
    
    # Send welcome email with credentials
    email_sent = await send_welcome_email(
        name=user_data.name,
        email=user_data.email,
        password=user_data.password,
        role=user_data.role
    )
    
    user_dict.pop("password", None)
    
    if email_sent:
        return {
            "message": "User created successfully and welcome email sent",
            "user": user_dict,
            "email_sent": True
        }
    else:
        return {
            "message": "User created successfully but email delivery failed. Please check email configuration.",
            "user": user_dict,
            "email_sent": False
        }

@api_router.get("/users/sample-template")
async def download_user_template(current_user: dict = Depends(require_admin)):
    # Get actual test IDs from database for reference
    tests = await db.tests.find({"status": "published"}, {"_id": 0, "id": 1, "title": 1}).limit(5).to_list(5)
    
    # Create sample CSV content with actual test IDs if available
    if tests and len(tests) > 0:
        test_examples = ";".join([test["id"] for test in tests[:2]])
        test_comments = "\n# Available Test IDs (use these in test_ids column, separate multiple IDs with semicolon):\n"
        for test in tests:
            test_comments += f"# {test['id']} - {test['title']}\n"
        
        csv_content = f"""name,email,password,role,test_ids
John Doe,john@example.com,John123,user,{test_examples}
Jane Smith,jane@example.com,Jane123,user,{tests[0]['id']}
Admin User,admin@example.com,Admin123,admin,
{test_comments}
# Notes:
# - role can be: user, admin
# - test_ids is optional (leave empty for admin)
# - Multiple test IDs should be separated by semicolon (;)
# - test_ids column is ignored for admin role"""
    else:
        csv_content = """name,email,password,role,test_ids
John Doe,john@example.com,John123,user,
Jane Smith,jane@example.com,Jane123,user,
Admin User,admin@example.com,Admin123,admin,
# Notes:
# - role can be: user, admin
# - test_ids column: Enter Test IDs separated by semicolon (;)
# - To get Test IDs: Go to Tests page, click on a test, copy the ID from URL
# - Example test_ids: abc123;def456;ghi789
# - test_ids is optional - leave empty if not assigning tests
# - test_ids column is ignored for admin role"""
    
    return {
        "filename": "user_template.csv",
        "content": csv_content
    }

@api_router.post("/users/bulk-upload")
async def bulk_upload_users(file: UploadFile = File(...), current_user: dict = Depends(require_admin)):
    try:
        contents = await file.read()
        df = pd.read_csv(io.BytesIO(contents)) if file.filename.endswith('.csv') else pd.read_excel(io.BytesIO(contents))
        
        users_added = 0
        errors = []
        
        for idx, row in df.iterrows():
            try:
                # Check if role is admin and user is not super admin
                if row.get('role') == 'admin' and current_user.get('role') != 'super_admin':
                    errors.append(f"Row {idx + 2}: Only super admin can create admin users")
                    continue
                
                # Check if user exists
                existing = await db.users.find_one({"email": row['email']}, {"_id": 0})
                if existing:
                    errors.append(f"Row {idx + 2}: Email {row['email']} already exists")
                    continue
                
                # Create user
                user = User(
                    name=row['name'],
                    email=row['email'],
                    role=row.get('role', 'user')
                )
                
                user_dict = user.model_dump()
                user_dict["password"] = hash_password(row['password'])
                
                await db.users.insert_one(user_dict)
                
                # Send welcome email
                await send_welcome_email(
                    name=row['name'],
                    email=row['email'],
                    password=row['password'],
                    role=row.get('role', 'user')
                )
                
                # Assign tests if provided
                if pd.notna(row.get('test_ids')) and row.get('test_ids'):
                    test_ids = str(row['test_ids']).split(';')
                    for test_id in test_ids:
                        test_id = test_id.strip()
                        assignment = await db.test_assignments.find_one({"test_id": test_id}, {"_id": 0})
                        if assignment:
                            await db.test_assignments.update_one(
                                {"test_id": test_id},
                                {"$addToSet": {"user_ids": user.id}}
                            )
                        else:
                            await db.test_assignments.insert_one({
                                "id": str(uuid.uuid4()),
                                "test_id": test_id,
                                "user_ids": [user.id],
                                "assigned_at": datetime.now(timezone.utc).isoformat()
                            })
                
                users_added += 1
            except Exception as e:
                errors.append(f"Row {idx + 2}: {str(e)}")
        
        audit = AuditLog(entity="user", action="bulk_upload", user_id=current_user["id"],
                         meta={"count": users_added})
        await db.audit_logs.insert_one(audit.model_dump())
        
        return {
            "message": f"Successfully uploaded {users_added} users",
            "users_added": users_added,
            "errors": errors
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")

@api_router.get("/users", response_model=List[User])
async def get_users(role: Optional[str] = None, current_user: dict = Depends(require_admin)):
    query = {}
    if role:
        query["role"] = role
    users = await db.users.find(query, {"_id": 0, "password": 0}).to_list(1000)
    return users

@api_router.put("/users/{user_id}/status")
async def update_user_status(user_id: str, status: str, current_user: dict = Depends(require_admin)):
    result = await db.users.update_one({"id": user_id}, {"$set": {"status": status}})
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="User not found")
    
    audit = AuditLog(entity="user", action="update_status", user_id=current_user["id"],
                     meta={"target_user": user_id, "status": status})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return {"message": "Status updated successfully"}

@api_router.delete("/users/{user_id}")
async def delete_user(user_id: str, current_user: dict = Depends(require_super_admin)):
    # Prevent deleting super admin
    user = await db.users.find_one({"id": user_id}, {"_id": 0})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    if user.get("role") == "super_admin":
        raise HTTPException(status_code=403, detail="Cannot delete super admin")
    
    # Delete user
    await db.users.delete_one({"id": user_id})
    
    # Remove from test assignments
    await db.test_assignments.update_many(
        {"user_ids": user_id},
        {"$pull": {"user_ids": user_id}}
    )
    
    # Delete user's attempts
    await db.attempts.delete_many({"user_id": user_id})
    
    audit = AuditLog(entity="user", action="delete", user_id=current_user["id"],
                     meta={"deleted_user_id": user_id, "deleted_role": user.get("role")})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return {"message": "User deleted successfully"}

# Question Bank Routes
@api_router.post("/question-banks", response_model=QuestionBank)
async def create_question_bank(bank_data: QuestionBankCreate, current_user: dict = Depends(require_admin)):
    bank = QuestionBank(**bank_data.model_dump(), created_by=current_user["id"])
    await db.question_banks.insert_one(bank.model_dump())
    
    audit = AuditLog(entity="question_bank", action="create", user_id=current_user["id"],
                     meta={"bank_id": bank.id})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return bank

@api_router.get("/question-banks", response_model=List[QuestionBank])
async def get_question_banks(current_user: dict = Depends(get_current_user)):
    banks = await db.question_banks.find({}, {"_id": 0}).to_list(1000)
    return banks

@api_router.get("/question-banks/{bank_id}", response_model=QuestionBank)
async def get_question_bank(bank_id: str, current_user: dict = Depends(get_current_user)):
    bank = await db.question_banks.find_one({"id": bank_id}, {"_id": 0})
    if not bank:
        raise HTTPException(status_code=404, detail="Question bank not found")
    return bank

@api_router.delete("/question-banks/{bank_id}")
async def delete_question_bank(bank_id: str, current_user: dict = Depends(require_admin)):
    result = await db.question_banks.delete_one({"id": bank_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Question bank not found")
    
    # Delete associated questions
    await db.questions.delete_many({"bank_id": bank_id})
    
    audit = AuditLog(entity="question_bank", action="delete", user_id=current_user["id"],
                     meta={"bank_id": bank_id})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return {"message": "Question bank deleted successfully"}

# Question Routes
class AIQuestionRequest(BaseModel):
    bank_id: str
    topic: str
    num_questions: int
    difficulty: str

@api_router.post("/questions/generate-ai")
async def generate_ai_questions(request: AIQuestionRequest, current_user: dict = Depends(require_admin)):
    # Verify bank exists
    bank = await db.question_banks.find_one({"id": request.bank_id})
    if not bank:
        raise HTTPException(status_code=404, detail="Question bank not found")
    
    try:
        from emergentintegrations.llm.chat import LlmChat, UserMessage
        
        # Initialize AI chat
        api_key = os.environ.get("EMERGENT_LLM_KEY")
        chat = LlmChat(
            api_key=api_key,
            session_id=f"question-gen-{uuid.uuid4()}",
            system_message="You are an expert educator and question creator. Generate high-quality multiple choice questions based on the given topic."
        ).with_model("openai", "gpt-4o-mini")
        
        # Create prompt
        prompt = f"""Generate {request.num_questions} multiple choice questions on the topic: {request.topic}
Difficulty level: {request.difficulty}

Requirements:
1. Each question should have exactly 4 choices
2. Mark the correct answer clearly
3. Provide a brief explanation for each answer
4. Format as JSON array with this structure:
[
  {{
    "question_text": "Question here?",
    "choices": ["Choice 1", "Choice 2", "Choice 3", "Choice 4"],
    "correct_answer": 0,
    "explanation": "Explanation here"
  }}
]

Return ONLY the JSON array, no additional text."""
        
        user_message = UserMessage(text=prompt)
        response = await chat.send_message(user_message)
        
        # Parse AI response
        questions_data = json.loads(response)
        
        questions_added = 0
        created_questions = []
        
        for q_data in questions_data:
            question = Question(
                bank_id=request.bank_id,
                question_type="mcq_single",
                question_text=q_data["question_text"],
                choices=q_data["choices"],
                correct_answer=q_data["correct_answer"],
                explanation=q_data.get("explanation", ""),
                difficulty=request.difficulty,
                tags=[request.topic],
                points=1
            )
            await db.questions.insert_one(question.model_dump())
            created_questions.append(question)
            questions_added += 1
        
        # Update bank question count
        await db.question_banks.update_one(
            {"id": request.bank_id},
            {"$inc": {"question_count": questions_added}}
        )
        
        audit = AuditLog(entity="question", action="ai_generate", user_id=current_user["id"],
                         meta={"bank_id": request.bank_id, "topic": request.topic, "count": questions_added})
        await db.audit_logs.insert_one(audit.model_dump())
        
        return {
            "message": f"Successfully generated {questions_added} questions",
            "questions": created_questions
        }
    
    except Exception as e:
        logger.error(f"AI generation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"AI generation failed: {str(e)}")

@api_router.post("/questions", response_model=Question)
async def create_question(question_data: QuestionCreate, current_user: dict = Depends(require_admin)):
    # Verify bank exists
    bank = await db.question_banks.find_one({"id": question_data.bank_id})
    if not bank:
        raise HTTPException(status_code=404, detail="Question bank not found")
    
    question = Question(**question_data.model_dump())
    await db.questions.insert_one(question.model_dump())
    
    # Update bank question count
    await db.question_banks.update_one(
        {"id": question_data.bank_id},
        {"$inc": {"question_count": 1}}
    )
    
    audit = AuditLog(entity="question", action="create", user_id=current_user["id"],
                     meta={"question_id": question.id, "bank_id": question_data.bank_id})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return question

@api_router.get("/questions/sample-template")
async def download_sample_template(current_user: dict = Depends(require_admin)):
    # Create sample CSV content
    csv_content = """question_type,question_text,choices,correct_answer,explanation,difficulty,tags,points,media_url
mcq_single,What is 2+2?,2|3|4|5,4,Basic addition,easy,math,1,
mcq_multiple,Select prime numbers,2|3|4|5,2;3,2 and 3 are prime numbers,medium,math,2,
true_false,The earth is flat,True|False,False,The earth is round,easy,science,1,
fill_blank,The capital of France is _____,,Paris,Paris is the capital,easy,geography,1,
short_answer,What is photosynthesis?,,Process by which plants make food,Open-ended answer,medium,biology,2,"""
    
    return {
        "filename": "question_template.csv",
        "content": csv_content
    }

@api_router.get("/questions/bank/{bank_id}", response_model=List[Question])
async def get_questions_by_bank(bank_id: str, current_user: dict = Depends(get_current_user)):
    questions = await db.questions.find({"bank_id": bank_id}, {"_id": 0}).to_list(1000)
    return questions

@api_router.get("/questions/{question_id}", response_model=Question)
async def get_question(question_id: str, current_user: dict = Depends(get_current_user)):
    question = await db.questions.find_one({"id": question_id}, {"_id": 0})
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    return question

@api_router.put("/questions/{question_id}", response_model=Question)
async def update_question(question_id: str, question_data: QuestionCreate, current_user: dict = Depends(require_admin)):
    result = await db.questions.update_one(
        {"id": question_id},
        {"$set": question_data.model_dump()}
    )
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Question not found")
    
    audit = AuditLog(entity="question", action="update", user_id=current_user["id"],
                     meta={"question_id": question_id})
    await db.audit_logs.insert_one(audit.model_dump())
    
    updated = await db.questions.find_one({"id": question_id}, {"_id": 0})
    return updated

@api_router.delete("/questions/{question_id}")
async def delete_question(question_id: str, current_user: dict = Depends(require_admin)):
    question = await db.questions.find_one({"id": question_id})
    if not question:
        raise HTTPException(status_code=404, detail="Question not found")
    
    await db.questions.delete_one({"id": question_id})
    
    # Update bank question count
    await db.question_banks.update_one(
        {"id": question["bank_id"]},
        {"$inc": {"question_count": -1}}
    )
    
    audit = AuditLog(entity="question", action="delete", user_id=current_user["id"],
                     meta={"question_id": question_id})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return {"message": "Question deleted successfully"}

@api_router.post("/upload/image")
async def upload_image(file: UploadFile = File(...), current_user: dict = Depends(require_admin)):
    # Validate file type
    if not file.content_type in ["image/jpeg", "image/png", "image/jpg"]:
        raise HTTPException(status_code=400, detail="Only JPEG and PNG images are supported")
    
    # Read file
    contents = await file.read()
    
    # Save file (in production, upload to S3 or similar)
    file_path = f"/app/uploads/{uuid.uuid4()}_{file.filename}"
    import os
    os.makedirs("/app/uploads", exist_ok=True)
    
    with open(file_path, "wb") as f:
        f.write(contents)
    
    # Return public URL (adjust based on your setup)
    public_url = f"/uploads/{os.path.basename(file_path)}"
    
    return {"url": public_url, "filename": file.filename}

@api_router.post("/questions/bulk-upload")
async def bulk_upload_questions(file: UploadFile = File(...), bank_id: str = Form(...), current_user: dict = Depends(require_admin)):
    # Verify bank exists
    bank = await db.question_banks.find_one({"id": bank_id})
    if not bank:
        raise HTTPException(status_code=404, detail="Question bank not found")
    
    try:
        contents = await file.read()
        df = pd.read_csv(io.BytesIO(contents)) if file.filename.endswith('.csv') else pd.read_excel(io.BytesIO(contents))
        
        questions_added = 0
        errors = []
        
        for idx, row in df.iterrows():
            try:
                question = Question(
                    bank_id=bank_id,
                    question_type=row.get('question_type', 'mcq_single'),
                    question_text=row['question_text'],
                    choices=str(row.get('choices', '')).split('|') if pd.notna(row.get('choices')) else [],
                    correct_answer=row['correct_answer'],
                    explanation=row.get('explanation', ''),
                    difficulty=row.get('difficulty', 'medium'),
                    tags=str(row.get('tags', '')).split(',') if pd.notna(row.get('tags')) else [],
                    points=int(row.get('points', 1))
                )
                await db.questions.insert_one(question.model_dump())
                questions_added += 1
            except Exception as e:
                errors.append(f"Row {idx + 2}: {str(e)}")
        
        # Update bank question count
        await db.question_banks.update_one(
            {"id": bank_id},
            {"$inc": {"question_count": questions_added}}
        )
        
        audit = AuditLog(entity="question", action="bulk_upload", user_id=current_user["id"],
                         meta={"bank_id": bank_id, "count": questions_added})
        await db.audit_logs.insert_one(audit.model_dump())
        
        return {
            "message": f"Successfully uploaded {questions_added} questions",
            "questions_added": questions_added,
            "errors": errors
        }
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing file: {str(e)}")

# Test Routes
@api_router.post("/tests", response_model=Test)
async def create_test(test_data: TestCreate, current_user: dict = Depends(require_admin)):
    test = Test(**test_data.model_dump(), created_by=current_user["id"])
    
    # Handle random selection
    if test_data.random_selection:
        rs = test_data.random_selection
        query = {"bank_id": rs.get("bank_id")}
        if rs.get("tags"):
            query["tags"] = {"$in": rs["tags"]}
        if rs.get("difficulty"):
            query["difficulty"] = rs["difficulty"]
        
        questions = await db.questions.find(query, {"_id": 0}).to_list(1000)
        random.shuffle(questions)
        selected = questions[:rs.get("count", 10)]
        test.question_ids = [q["id"] for q in selected]
    
    # Calculate total points
    if test.question_ids:
        questions = await db.questions.find({"id": {"$in": test.question_ids}}, {"_id": 0}).to_list(1000)
        test.total_points = sum(q.get("points", 1) for q in questions)
    
    await db.tests.insert_one(test.model_dump())
    
    audit = AuditLog(entity="test", action="create", user_id=current_user["id"],
                     meta={"test_id": test.id})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return test

@api_router.get("/tests", response_model=List[Test])
async def get_tests(current_user: dict = Depends(get_current_user)):
    if current_user["role"] == "admin":
        tests = await db.tests.find({}, {"_id": 0}).to_list(1000)
    else:
        # Get assigned tests for user
        assignments = await db.test_assignments.find(
            {"user_ids": current_user["id"]},
            {"_id": 0}
        ).to_list(1000)
        test_ids = [a["test_id"] for a in assignments]
        tests = await db.tests.find({"id": {"$in": test_ids}, "status": "published"}, {"_id": 0}).to_list(1000)
    return tests

@api_router.get("/tests/{test_id}", response_model=Test)
async def get_test(test_id: str, current_user: dict = Depends(get_current_user)):
    test = await db.tests.find_one({"id": test_id}, {"_id": 0})
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    return test

@api_router.put("/tests/{test_id}/status")
async def update_test_status(test_id: str, status: str, current_user: dict = Depends(require_admin)):
    result = await db.tests.update_one({"id": test_id}, {"$set": {"status": status}})
    if result.modified_count == 0:
        raise HTTPException(status_code=404, detail="Test not found")
    
    audit = AuditLog(entity="test", action="update_status", user_id=current_user["id"],
                     meta={"test_id": test_id, "status": status})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return {"message": "Test status updated successfully"}

@api_router.delete("/tests/{test_id}")
async def delete_test(test_id: str, current_user: dict = Depends(require_admin)):
    result = await db.tests.delete_one({"id": test_id})
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Test not found")
    
    # Delete all associated attempts
    await db.attempts.delete_many({"test_id": test_id})
    
    # Delete all test assignments
    await db.test_assignments.delete_many({"test_id": test_id})
    
    audit = AuditLog(entity="test", action="delete", user_id=current_user["id"],
                     meta={"test_id": test_id})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return {"message": "Test deleted successfully"}

# Test Assignment Routes
@api_router.post("/test-assignments")
async def assign_test(assignment: TestAssignment, current_user: dict = Depends(require_admin)):
    # Verify test exists
    test = await db.tests.find_one({"id": assignment.test_id})
    if not test:
        raise HTTPException(status_code=404, detail="Test not found")
    
    await db.test_assignments.insert_one(assignment.model_dump())
    
    audit = AuditLog(entity="test_assignment", action="create", user_id=current_user["id"],
                     meta={"test_id": assignment.test_id, "user_count": len(assignment.user_ids)})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return {"message": "Test assigned successfully"}

@api_router.get("/test-assignments/test/{test_id}")
async def get_test_assignments(test_id: str, current_user: dict = Depends(require_admin)):
    assignments = await db.test_assignments.find({"test_id": test_id}, {"_id": 0}).to_list(1000)
    return assignments

# Test Attempt Routes
@api_router.post("/attempts/start")
async def start_attempt(attempt_data: AttemptCreate, current_user: dict = Depends(get_current_user)):
    # Check if user is assigned to this test
    assignment = await db.test_assignments.find_one({
        "test_id": attempt_data.test_id,
        "user_ids": current_user["id"]
    })
    if not assignment and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Test not assigned to user")
    
    # Check test exists and is published
    test = await db.tests.find_one({"id": attempt_data.test_id})
    if not test or test["status"] != "published":
        raise HTTPException(status_code=404, detail="Test not available")
    
    # Check attempts allowed
    previous_attempts = await db.attempts.count_documents({
        "test_id": attempt_data.test_id,
        "user_id": current_user["id"]
    })
    
    if previous_attempts >= test["config"]["attempts_allowed"]:
        raise HTTPException(status_code=400, detail="Maximum attempts reached")
    
    attempt = Attempt(
        test_id=attempt_data.test_id,
        user_id=current_user["id"]
    )
    
    await db.attempts.insert_one(attempt.model_dump())
    
    audit = AuditLog(entity="attempt", action="start", user_id=current_user["id"],
                     meta={"test_id": attempt_data.test_id, "attempt_id": attempt.id})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return attempt

@api_router.get("/attempts/{attempt_id}")
async def get_attempt(attempt_id: str, current_user: dict = Depends(get_current_user)):
    attempt = await db.attempts.find_one({"id": attempt_id}, {"_id": 0})
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    
    # Check if user owns the attempt or is admin
    if attempt["user_id"] != current_user["id"] and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Access denied")
    
    return attempt

@api_router.post("/attempts/submit")
async def submit_attempt(submission: SubmitAnswers, current_user: dict = Depends(get_current_user)):
    attempt = await db.attempts.find_one({"id": submission.attempt_id})
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    
    if attempt["user_id"] != current_user["id"]:
        raise HTTPException(status_code=403, detail="Access denied")
    
    if attempt["status"] != "in_progress":
        raise HTTPException(status_code=400, detail="Attempt already submitted")
    
    # Get test and questions
    test = await db.tests.find_one({"id": attempt["test_id"]})
    questions = await db.questions.find({"id": {"$in": test["question_ids"]}}, {"_id": 0}).to_list(1000)
    question_map = {q["id"]: q for q in questions}
    
    # Calculate score
    total_score = 0
    answers_data = []
    
    for answer in submission.answers:
        question = question_map.get(answer.question_id)
        if not question:
            continue
        
        is_correct = False
        
        if question["question_type"] in ["mcq_single", "true_false"]:
            is_correct = str(answer.answer).lower() == str(question["correct_answer"]).lower()
        elif question["question_type"] == "mcq_multiple":
            is_correct = set(answer.answer) == set(question["correct_answer"])
        elif question["question_type"] in ["fill_blank", "short_answer"]:
            is_correct = str(answer.answer).strip().lower() == str(question["correct_answer"]).strip().lower()
        
        points_earned = question.get("points", 1) if is_correct else (-test["config"]["negative_marking"] if test["config"]["negative_marking"] > 0 else 0)
        total_score += points_earned
        
        answers_data.append({
            "question_id": answer.question_id,
            "answer": answer.answer,
            "is_correct": is_correct,
            "points_earned": points_earned,
            "time_spent": answer.time_spent
        })
    
    # Calculate percentage
    percentage = (total_score / test["total_points"] * 100) if test["total_points"] > 0 else 0
    
    # Update attempt
    await db.attempts.update_one(
        {"id": submission.attempt_id},
        {"$set": {
            "status": "completed",
            "end_time": datetime.now(timezone.utc).isoformat(),
            "score": total_score,
            "percentage": percentage,
            "answers": answers_data
        }}
    )
    
    audit = AuditLog(entity="attempt", action="submit", user_id=current_user["id"],
                     meta={"attempt_id": submission.attempt_id, "score": total_score})
    await db.audit_logs.insert_one(audit.model_dump())
    
    return {
        "score": total_score,
        "percentage": percentage,
        "total_points": test["total_points"],
        "passed": percentage >= test["config"]["pass_percentage"]
    }

@api_router.get("/attempts/test/{test_id}/my-attempts")
async def get_my_attempts(test_id: str, current_user: dict = Depends(get_current_user)):
    attempts = await db.attempts.find(
        {"test_id": test_id, "user_id": current_user["id"]},
        {"_id": 0}
    ).to_list(1000)
    return attempts

@api_router.get("/attempts/test/{test_id}/all-attempts")
async def get_all_attempts(test_id: str, current_user: dict = Depends(require_admin)):
    attempts = await db.attempts.find({"test_id": test_id}, {"_id": 0}).to_list(1000)
    return attempts

# Proctoring Routes
@api_router.post("/proctoring/event")
async def log_proctoring_event(event: ProctoringEvent, current_user: dict = Depends(get_current_user)):
    await db.proctoring_events.insert_one(event.model_dump())
    
    # Update attempt violation count
    attempt = await db.attempts.find_one({"id": event.attempt_id})
    if attempt:
        new_count = attempt.get("proctoring_violations", 0) + 1
        proctoring_events = attempt.get("proctoring_events", [])
        proctoring_events.append(event.id)
        
        await db.attempts.update_one(
            {"id": event.attempt_id},
            {"$set": {
                "proctoring_violations": new_count,
                "proctoring_events": proctoring_events
            }}
        )
        
        # Check if should terminate
        test = await db.tests.find_one({"id": attempt["test_id"]})
        if test and event.event_type in ["tab_switch", "fullscreen_exit"]:
            if new_count >= test["config"].get("tab_switch_limit", 3):
                await db.attempts.update_one(
                    {"id": event.attempt_id},
                    {"$set": {"status": "terminated"}}
                )
                return {"terminated": True, "message": "Test terminated due to violations"}
    
    return {"terminated": False, "violations": new_count}

@api_router.get("/proctoring/events/{attempt_id}")
async def get_proctoring_events(attempt_id: str, current_user: dict = Depends(require_admin)):
    events = await db.proctoring_events.find({"attempt_id": attempt_id}, {"_id": 0}).to_list(1000)
    return events

# Analytics Routes
@api_router.get("/analytics/test/{test_id}")
async def get_test_analytics(test_id: str, current_user: dict = Depends(require_admin)):
    attempts = await db.attempts.find(
        {"test_id": test_id, "status": "completed"},
        {"_id": 0}
    ).to_list(1000)
    
    if not attempts:
        return {
            "total_attempts": 0,
            "average_score": 0,
            "pass_rate": 0,
            "score_distribution": []
        }
    
    scores = [a["score"] for a in attempts]
    percentages = [a["percentage"] for a in attempts]
    
    test = await db.tests.find_one({"id": test_id})
    pass_percentage = test["config"]["pass_percentage"] if test else 40
    passed = sum(1 for p in percentages if p >= pass_percentage)
    
    return {
        "total_attempts": len(attempts),
        "average_score": sum(scores) / len(scores),
        "average_percentage": sum(percentages) / len(percentages),
        "pass_rate": (passed / len(attempts) * 100) if attempts else 0,
        "highest_score": max(scores),
        "lowest_score": min(scores),
        "score_distribution": {
            "0-25": sum(1 for p in percentages if p < 25),
            "25-50": sum(1 for p in percentages if 25 <= p < 50),
            "50-75": sum(1 for p in percentages if 50 <= p < 75),
            "75-100": sum(1 for p in percentages if p >= 75)
        }
    }

# Export Routes
@api_router.get("/export/test/{test_id}/csv")
async def export_test_results_csv(test_id: str, current_user: dict = Depends(require_admin)):
    attempts = await db.attempts.find(
        {"test_id": test_id, "status": "completed"},
        {"_id": 0}
    ).to_list(1000)
    
    if not attempts:
        raise HTTPException(status_code=404, detail="No attempts found")
    
    # Get user details
    user_ids = [a["user_id"] for a in attempts]
    users = await db.users.find({"id": {"$in": user_ids}}, {"_id": 0, "password": 0}).to_list(1000)
    user_map = {u["id"]: u for u in users}
    
    # Prepare data
    data = []
    for attempt in attempts:
        user = user_map.get(attempt["user_id"], {})
        data.append({
            "Name": user.get("name", "N/A"),
            "Email": user.get("email", "N/A"),
            "Score": attempt["score"],
            "Percentage": f"{attempt['percentage']:.2f}%",
            "Start Time": attempt["start_time"],
            "End Time": attempt.get("end_time", "N/A"),
            "Status": attempt["status"],
            "Violations": attempt.get("proctoring_violations", 0)
        })
    
    df = pd.DataFrame(data)
    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False)
    csv_data = csv_buffer.getvalue()
    
    return {
        "filename": f"test_{test_id}_results.csv",
        "data": csv_data
    }

@api_router.get("/export/test/{test_id}/excel")
async def export_test_results_excel(test_id: str, current_user: dict = Depends(require_admin)):
    attempts = await db.attempts.find(
        {"test_id": test_id, "status": "completed"},
        {"_id": 0}
    ).to_list(1000)
    
    if not attempts:
        raise HTTPException(status_code=404, detail="No attempts found")
    
    # Get user details
    user_ids = [a["user_id"] for a in attempts]
    users = await db.users.find({"id": {"$in": user_ids}}, {"_id": 0, "password": 0}).to_list(1000)
    user_map = {u["id"]: u for u in users}
    
    # Create Excel file
    output = io.BytesIO()
    workbook = xlsxwriter.Workbook(output)
    worksheet = workbook.add_worksheet()
    
    # Headers
    headers = ["Name", "Email", "Score", "Percentage", "Start Time", "End Time", "Status", "Violations"]
    for col, header in enumerate(headers):
        worksheet.write(0, col, header)
    
    # Data
    for row, attempt in enumerate(attempts, start=1):
        user = user_map.get(attempt["user_id"], {})
        worksheet.write(row, 0, user.get("name", "N/A"))
        worksheet.write(row, 1, user.get("email", "N/A"))
        worksheet.write(row, 2, attempt["score"])
        worksheet.write(row, 3, f"{attempt['percentage']:.2f}%")
        worksheet.write(row, 4, attempt["start_time"])
        worksheet.write(row, 5, attempt.get("end_time", "N/A"))
        worksheet.write(row, 6, attempt["status"])
        worksheet.write(row, 7, attempt.get("proctoring_violations", 0))
    
    workbook.close()
    output.seek(0)
    
    return {
        "filename": f"test_{test_id}_results.xlsx",
        "data": base64.b64encode(output.read()).decode()
    }

@api_router.get("/export/attempt/{attempt_id}/pdf")
async def export_attempt_report_pdf(attempt_id: str, current_user: dict = Depends(get_current_user)):
    attempt = await db.attempts.find_one({"id": attempt_id}, {"_id": 0})
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    
    # Check access
    if attempt["user_id"] != current_user["id"] and current_user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Access denied")
    
    # Get user and test details
    user = await db.users.find_one({"id": attempt["user_id"]}, {"_id": 0, "password": 0})
    test = await db.tests.find_one({"id": attempt["test_id"]}, {"_id": 0})
    
    # Create PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    elements = []
    styles = getSampleStyleSheet()
    
    # Title
    title_style = ParagraphStyle(
        'CustomTitle',
        parent=styles['Heading1'],
        fontSize=24,
        textColor=colors.HexColor('#1e3a8a'),
        spaceAfter=30
    )
    elements.append(Paragraph("Test Results Report", title_style))
    elements.append(Spacer(1, 0.2*inch))
    
    # User Info
    elements.append(Paragraph(f"<b>Name:</b> {user.get('name', 'N/A')}", styles['Normal']))
    elements.append(Paragraph(f"<b>Email:</b> {user.get('email', 'N/A')}", styles['Normal']))
    elements.append(Paragraph(f"<b>Test:</b> {test.get('title', 'N/A')}", styles['Normal']))
    elements.append(Spacer(1, 0.3*inch))
    
    # Score Info
    elements.append(Paragraph(f"<b>Score:</b> {attempt['score']} / {test['total_points']}", styles['Heading2']))
    elements.append(Paragraph(f"<b>Percentage:</b> {attempt['percentage']:.2f}%", styles['Heading2']))
    elements.append(Paragraph(f"<b>Status:</b> {'Passed' if attempt['percentage'] >= test['config']['pass_percentage'] else 'Failed'}", styles['Heading2']))
    elements.append(Spacer(1, 0.3*inch))
    
    # Timestamps
    elements.append(Paragraph(f"<b>Start Time:</b> {attempt['start_time']}", styles['Normal']))
    elements.append(Paragraph(f"<b>End Time:</b> {attempt.get('end_time', 'N/A')}", styles['Normal']))
    
    doc.build(elements)
    buffer.seek(0)
    
    return {
        "filename": f"report_{attempt_id}.pdf",
        "data": base64.b64encode(buffer.read()).decode()
    }

# Audit Logs
@api_router.get("/audit-logs")
async def get_audit_logs(
    entity: Optional[str] = None,
    action: Optional[str] = None,
    limit: int = 100,
    current_user: dict = Depends(require_admin)
):
    query = {}
    if entity:
        query["entity"] = entity
    if action:
        query["action"] = action
    
    logs = await db.audit_logs.find(query, {"_id": 0}).sort("timestamp", -1).limit(limit).to_list(limit)
    return logs

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
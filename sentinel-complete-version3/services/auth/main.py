"""
Auth & KYC Service - SENTINEL-FRAUD-SOC v2
Authentification JWT + Vérification d'identité
"""
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from jose import JWTError, jwt
from datetime import datetime, timedelta
from passlib.context import CryptContext
import httpx
import structlog

logger = structlog.get_logger()

# ========== CONFIGURATION ==========
SECRET_KEY = "jwt_super_secret_sentinel_2026_change_in_production"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

# ========== APP ==========
app = FastAPI(
    title="Sentinel Auth & KYC Service",
    version="2.0.0",
    description="Authentification et vérification d'identité"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# OAuth2
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

# ========== MODELS ==========
class User(BaseModel):
    username: str
    email: str
    kyc_verified: bool = False

class Token(BaseModel):
    access_token: str
    token_type: str

class KYCRequest(BaseModel):
    document_id: str
    document_type: str  # passport, id_card, driver_license

# ========== BASE DE DONNÉES MOCK ==========
# En production, connectez à PostgreSQL
FAKE_USERS_DB = {
    "admin": {
        "username": "admin",
        "email": "admin@sentinel.io",
        "hashed_password": pwd_context.hash("Admin@Sentinel2026!"),
        "kyc_verified": True
    },
    "analyst": {
        "username": "analyst",
        "email": "analyst@sentinel.io",
        "hashed_password": pwd_context.hash("Analyst@2026!"),
        "kyc_verified": True
    }
}

# ========== FONCTIONS UTILITAIRES ==========
def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict, expires_delta: timedelta = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def get_user(username: str):
    if username in FAKE_USERS_DB:
        user_dict = FAKE_USERS_DB[username]
        return user_dict
    return None

def authenticate_user(username: str, password: str):
    user = get_user(username)
    if not user:
        return False
    if not verify_password(password, user["hashed_password"]):
        return False
    return user

async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception
    
    user = get_user(username)
    if user is None:
        raise credentials_exception
    return user

# ========== ROUTES ==========
@app.post("/auth/login", response_model=Token)
async def login(form_data: OAuth2PasswordRequestForm = Depends()):
    """
    Authentification par username/password
    
    **Credentials de démo:**
    - admin / Admin@Sentinel2026!
    - analyst / Analyst@2026!
    """
    user = authenticate_user(form_data.username, form_data.password)
    
    if not user:
        logger.warning("login_failed", username=form_data.username)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants incorrects",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    access_token = create_access_token(data={"sub": user["username"]})
    
    logger.info("login_successful", username=user["username"])
    
    return {
        "access_token": access_token,
        "token_type": "bearer"
    }

@app.get("/auth/me", response_model=User)
async def read_users_me(current_user: dict = Depends(get_current_user)):
    """Récupère les informations de l'utilisateur connecté"""
    return User(
        username=current_user["username"],
        email=current_user["email"],
        kyc_verified=current_user.get("kyc_verified", False)
    )

@app.post("/kyc/verify")
async def verify_kyc(
    kyc_request: KYCRequest,
    current_user: dict = Depends(get_current_user)
):
    """
    Vérification KYC via API externe (Veriff/Jumio)
    
    En production, appelle une vraie API de vérification d'identité
    """
    logger.info(
        "kyc_verification_requested",
        username=current_user["username"],
        document_type=kyc_request.document_type
    )
    
    # Mock - En production, appel à l'API KYC
    async with httpx.AsyncClient() as client:
        # response = await client.post(
        #     "https://api.veriff.com/v1/sessions",
        #     headers={"X-AUTH-CLIENT": "your_api_key"},
        #     json={"document_id": kyc_request.document_id}
        # )
        
        # Mock response
        mock_response = {
            "verified": True,
            "confidence_score": 0.95,
            "document_type": kyc_request.document_type,
            "timestamp": datetime.utcnow().isoformat()
        }
    
    logger.info("kyc_verification_completed", username=current_user["username"])
    
    return {
        "status": "verified",
        "user": current_user["username"],
        "kyc_data": mock_response
    }

@app.post("/auth/register")
async def register(username: str, email: str, password: str):
    """
    Enregistrement d'un nouvel utilisateur
    
    ⚠️ En production, ajouter validation email, captcha, etc.
    """
    if username in FAKE_USERS_DB:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Utilisateur déjà existant"
        )
    
    hashed_password = pwd_context.hash(password)
    
    FAKE_USERS_DB[username] = {
        "username": username,
        "email": email,
        "hashed_password": hashed_password,
        "kyc_verified": False
    }
    
    logger.info("user_registered", username=username)
    
    return {"message": "Utilisateur créé avec succès", "username": username}

@app.get("/health")
async def health():
    """Health check"""
    return {
        "status": "healthy",
        "service": "auth",
        "users_count": len(FAKE_USERS_DB)
    }

@app.get("/")
async def root():
    return {
        "service": "Sentinel Auth & KYC Service",
        "version": "2.0.0",
        "status": "operational"
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
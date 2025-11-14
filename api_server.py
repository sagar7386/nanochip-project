"""
FastAPI server for paper quality prediction.
Accepts image uploads from ESP32-CAM and returns predictions.
Perfect for IoT/hardware integration with conveyor belt systems.
"""

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import tensorflow as tf
from PIL import Image
import numpy as np
import io
import os
from typing import Optional
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Paper Quality Prediction API",
    description="API for ESP32-CAM to send images and get paper quality predictions",
    version="1.0.0"
)

# Enable CORS for hardware requests
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow requests from any origin (hardware/cloud)
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Model path
MODEL_PATH = "model.h5"
model = None


def load_model():
    """Load the trained Keras model."""
    global model
    if model is None:
        if not os.path.exists(MODEL_PATH):
            raise FileNotFoundError(f"Model not found at {MODEL_PATH}. Please place your model.h5 file in the same directory.")
        try:
            model = tf.keras.models.load_model(MODEL_PATH)
            logger.info(f"Model loaded successfully from {MODEL_PATH}")
        except Exception as e:
            logger.error(f"Failed to load model: {e}")
            raise
    return model


@app.on_event("startup")
async def startup():
    """Load model on server startup."""
    try:
        load_model()
    except Exception as e:
        logger.error(f"Startup error: {e}")


@app.get("/")
async def root():
    """Health check endpoint."""
    return {
        "status": "running",
        "service": "Paper Quality Prediction API",
        "endpoints": {
            "health": "/health",
            "predict": "/predict (POST)",
            "docs": "/docs"
        }
    }


@app.get("/health")
async def health():
    """Health check for monitoring."""
    return {
        "status": "healthy",
        "model_loaded": model is not None
    }


@app.post("/predict")
async def predict(file: UploadFile = File(...)):
    """
    Predict paper quality from an image.
    
    Args:
        file: Image file (jpg, png, jpeg)
    
    Returns:
        {
            "prediction": "good paper" or "bad paper",
            "confidence": 0.0-1.0,
            "raw_value": 0.0-1.0,
            "status": "success"
        }
    """
    try:
        # Verify file type
        if file.content_type not in ["image/jpeg", "image/png", "image/jpg"]:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type: {file.content_type}. Expected jpg, jpeg, or png."
            )
        
        # Read image
        contents = await file.read()
        img = Image.open(io.BytesIO(contents))
        
        # Resize to model input size (128x128)
        img = img.resize((128, 128))
        
        # Convert to array and normalize
        img_array = np.array(img, dtype=np.float32) / 255.0
        
        # Add batch dimension
        img_array = np.expand_dims(img_array, axis=0)
        
        # Get model prediction
        model_obj = load_model()
        prediction = model_obj.predict(img_array, verbose=0)
        predicted_value = float(prediction[0][0])
        
        # Map to label
        if predicted_value >= 0.5:
            label = "bad paper"
        else:
            label = "good paper"
        
        # Log prediction
        logger.info(f"Prediction: {label} (confidence: {predicted_value:.2%})")
        
        return JSONResponse({
            "prediction": label,
            "confidence": round(predicted_value, 4),
            "raw_value": round(predicted_value, 4),
            "status": "success",
            "message": f"Product quality: {label}"
        })
    
    except HTTPException as e:
        logger.error(f"HTTP Error: {e.detail}")
        raise
    except Exception as e:
        logger.error(f"Prediction error: {str(e)}")
        raise HTTPException(
            status_code=500,
            detail=f"Prediction failed: {str(e)}"
        )


@app.post("/predict_batch")
async def predict_batch(files: list = File(...)):
    """
    Batch predict from multiple images (optional).
    
    Args:
        files: List of image files
    
    Returns:
        List of predictions
    """
    results = []
    for file in files:
        try:
            contents = await file.read()
            img = Image.open(io.BytesIO(contents))
            img = img.resize((128, 128))
            img_array = np.array(img, dtype=np.float32) / 255.0
            img_array = np.expand_dims(img_array, axis=0)
            
            model_obj = load_model()
            prediction = model_obj.predict(img_array, verbose=0)
            predicted_value = float(prediction[0][0])
            
            label = "bad paper" if predicted_value >= 0.5 else "good paper"
            
            results.append({
                "filename": file.filename,
                "prediction": label,
                "confidence": round(predicted_value, 4),
                "status": "success"
            })
        except Exception as e:
            results.append({
                "filename": file.filename,
                "status": "error",
                "message": str(e)
            })
    
    return {"predictions": results}


if __name__ == "__main__":
    import uvicorn
    # Run: uvicorn api_server:app --host 0.0.0.0 --port 8000 --reload
    uvicorn.run(app, host="0.0.0.0", port=8000)

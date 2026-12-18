"""
OCULA Image Quality Assessment and Selective Enhancement Module
Provides automatic brightness correction, CLAHE contrast improvement,
Laplacian sharpness evaluation, and gentle edge-preserving denoising.
"""

import cv2
import numpy as np
from PIL import Image
from typing import Dict, Any, Tuple, List


def analyze_image_quality(img_rgb: np.ndarray) -> Dict[str, Any]:
    """
    Measure key ocular image quality metrics:
    - Brightness (Luminance mean in LAB)
    - Contrast (Luminance standard deviation in LAB)
    - Sharpness (Laplacian variance of grayscale)
    - Noise level (Mean absolute deviation of high frequencies)
    """
    if img_rgb.size == 0:
        return {
            "brightness": 0.0,
            "contrast": 0.0,
            "sharpness": 0.0,
            "noise_level": 0.0,
            "is_dark": True,
            "is_severely_dark": True,
            "is_bright": False,
            "is_severely_bright": False,
            "is_low_contrast": True,
            "is_blurry": True,
            "is_severely_blurry": True,
            "is_noisy": False,
            "needs_enhancement": True,
            "is_acceptable": False
        }

    # Convert to LAB for perceptual luminance analysis
    lab = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2LAB)
    l_chan = lab[:, :, 0]
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY)

    brightness = float(np.mean(l_chan))
    contrast = float(np.std(l_chan))
    sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())

    # Estimate noise from high-frequency residue (difference from gentle median filter)
    med = cv2.medianBlur(gray, 3)
    noise_level = float(np.mean(np.abs(gray.astype(np.float32) - med.astype(np.float32))))

    # Quality classification thresholds calibrated for ocular images
    is_severely_dark = brightness < 18.0
    is_dark = brightness < 70.0

    is_severely_bright = brightness > 242.0
    is_bright = brightness > 190.0

    is_low_contrast = contrast < 24.0
    is_severely_blurry = sharpness < 12.0
    is_blurry = sharpness < 30.0
    is_noisy = noise_level > 6.5

    needs_enhancement = (is_dark or is_bright or is_low_contrast or is_blurry or is_noisy)

    # An image is clinically acceptable if within operational thresholds
    is_acceptable = (
        not is_severely_dark and
        not is_severely_bright and
        sharpness >= 12.0 and
        contrast >= 14.0
    )

    return {
        "brightness": round(brightness, 1),
        "contrast": round(contrast, 1),
        "sharpness": round(sharpness, 1),
        "noise_level": round(noise_level, 2),
        "is_dark": is_dark,
        "is_severely_dark": is_severely_dark,
        "is_bright": is_bright,
        "is_severely_bright": is_severely_bright,
        "is_low_contrast": is_low_contrast,
        "is_blurry": is_blurry,
        "is_severely_blurry": is_severely_blurry,
        "is_noisy": is_noisy,
        "needs_enhancement": needs_enhancement,
        "is_acceptable": is_acceptable
    }


def enhance_image_selectively(img_rgb: np.ndarray, quality: Dict[str, Any]) -> Tuple[np.ndarray, List[str]]:
    """
    Selectively enhance an ocular image according to detected quality flaws.
    Never over-processes images that are already good.
    """
    enhanced = img_rgb.copy()
    actions = []

    # 1. Noise Reduction: Apply mild bilateral filter only when noisy
    if quality.get("is_noisy", False):
        enhanced = cv2.bilateralFilter(enhanced, d=5, sigmaColor=25, sigmaSpace=25)
        actions.append("Bilateral edge-preserving noise reduction")

    # 2. Brightness Correction via Targeted Gamma Curve
    b = quality.get("brightness", 128.0)
    if quality.get("is_dark", False) and b > 5.0:
        # Dynamic gamma to safely lift shadows toward ~115
        gamma = max(0.40, min(0.85, np.log(115.0 / 255.0) / np.log(max(b, 10.0) / 255.0)))
        inv_gamma = 1.0 / gamma
        lut = np.array([((i / 255.0) ** inv_gamma) * 255 for i in np.arange(0, 256)]).astype("uint8")
        enhanced = cv2.LUT(enhanced, lut)
        actions.append(f"Adaptive gamma brightening (gamma={gamma:.2f})")
    elif quality.get("is_bright", False) and b < 250.0:
        # Dynamic gamma to recover blown highlights toward ~145
        gamma = min(1.5, max(1.15, np.log(145.0 / 255.0) / np.log(min(b, 245.0) / 255.0)))
        inv_gamma = 1.0 / gamma
        lut = np.array([((i / 255.0) ** inv_gamma) * 255 for i in np.arange(0, 256)]).astype("uint8")
        enhanced = cv2.LUT(enhanced, lut)
        actions.append(f"Highlight recovery adjustment (gamma={gamma:.2f})")

    # 3. Contrast Improvement via CLAHE on Luminance (LAB L-channel)
    if quality.get("is_low_contrast", False) or quality.get("is_dark", False):
        lab = cv2.cvtColor(enhanced, cv2.COLOR_RGB2LAB)
        l, a, b_chan = cv2.split(lab)
        clahe = cv2.createCLAHE(clipLimit=1.4, tileGridSize=(8, 8))
        l_enhanced = clahe.apply(l)
        lab_enhanced = cv2.merge((l_enhanced, a, b_chan))
        enhanced = cv2.cvtColor(lab_enhanced, cv2.COLOR_LAB2RGB)
        actions.append("CLAHE local contrast enhancement")

    # 4. Sharpness Restoration (Unsharp Masking for soft focus / blur)
    if quality.get("is_blurry", False) or quality.get("is_severely_blurry", False):
        gaussian = cv2.GaussianBlur(enhanced, (0, 0), 1.5)
        enhanced = cv2.addWeighted(enhanced, 1.4, gaussian, -0.4, 0)
        actions.append("Gentle unsharp mask edge restoration")

    return enhanced, actions


def classify_and_preprocess_image(
    pil_img: Image.Image,
    is_sample: bool = False
) -> Dict[str, Any]:
    """
    Complete Case A / Case B / Case C Workflow:
    - Case A: Good-quality image (process as-is)
    - Case B: Slightly poor image (automatically enhanced & rechecked)
    - Case C: Poor image (unusable even after attempted preprocessing -> Inconclusive)
    """
    # Keep original image completely untouched
    orig_rgb = np.array(pil_img.convert("RGB"))

    # For preset clinical samples, preserve original quality
    if is_sample:
        init_q = analyze_image_quality(orig_rgb)
        return {
            "case": "A",
            "is_usable": True,
            "unusable_reason": None,
            "processed_pil": pil_img,
            "quality_initial": init_q,
            "quality_final": init_q,
            "actions": ["Preserved original sample image quality"]
        }

    # Initial quality check
    initial_quality = analyze_image_quality(orig_rgb)

    # CASE A: Good-quality image (sufficient brightness, contrast, and sharpness)
    if initial_quality["is_acceptable"] and not initial_quality["needs_enhancement"]:
        return {
            "case": "A",
            "is_usable": True,
            "unusable_reason": None,
            "processed_pil": pil_img,
            "quality_initial": initial_quality,
            "quality_final": initial_quality,
            "actions": ["Direct inference (sufficient initial quality)"]
        }

    # CASE B or CASE C: Attempt suitable preprocessing first
    enhanced_rgb, actions = enhance_image_selectively(orig_rgb, initial_quality)
    final_quality = analyze_image_quality(enhanced_rgb)

    # Recheck image quality after enhancement
    if final_quality["is_acceptable"]:
        # Case B: Improved to clinically usable quality
        enhanced_pil = Image.fromarray(enhanced_rgb)
        return {
            "case": "B",
            "is_usable": True,
            "unusable_reason": None,
            "processed_pil": enhanced_pil,
            "quality_initial": initial_quality,
            "quality_final": final_quality,
            "actions": actions
        }
    else:
        # Case C: Remains unsuitable for reliable screening
        inconclusive_msg = (
            "Your uploaded eye image is unclear, and we could not generate a reliable screening result. "
            "Please upload a clearer eye photograph with proper lighting and focus."
        )

        return {
            "case": "C",
            "is_usable": False,
            "unusable_reason": inconclusive_msg,
            "processed_pil": pil_img,
            "quality_initial": initial_quality,
            "quality_final": final_quality,
            "actions": actions
        }

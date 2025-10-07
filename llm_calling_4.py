import json
import requests
import os
import re
import time
import psutil
import signal
from typing import List, Dict, Optional


# =========================
# CONFIGURATION BLOCK
# =========================

API_URL = "http://localhost:1234/v1/chat/completions"
MODEL = "huihui-ai_-_qwen2.5-14b-instruct-abliterated-v2"
PROMPT_PATH = r"C:\AI\ComfyUI\workflows\progressive_prompts.json"
MAX_RETRIES = 10  # More robust retry count

# =========================
# USER INPUT BLOCK
# =========================

print("[*] Launching Prompt Generator...")

print("\nSelect Mode:")
print("1. Story Mode - Generate a complete narrative")
print("2. Character Mode - Focus on characters")
    
mode_selection = input("Enter choice (1 or 2): ").strip()

if mode_selection == "1":
    # Story Mode
    story_theme = input("Enter story theme: ").strip()
    scene_count = int(input("Number of scenes (don't tell 100): ").strip())
    print(f"[*] Story Mode Selected")
    print(f"[*] Story theme: {story_theme}")
    print(f"[*] Number of scenes: {scene_count}")
    
elif mode_selection == "2":
    # Character Mode
    character_name = input("Character name: ").strip()
    character_description = input("Character description: ").strip()
    scene_count = int(input("Number of character prompts: ").strip())
    print(f"[*] Character Mode Selected")
    print(f"[*] Character: {character_name}")
    print(f"[*] Description: {character_description}")
    print(f"[*] Number of prompts: {scene_count}")
    
else:
    print("[!] Invalid choice, defaulting to Story Mode")
    story_theme = input("Enter story theme: ").strip()
    scene_count = int(input("Number of scenes (don't tell 100): ").strip())
    mode_selection = "1"

# =========================
# ENHANCED MODE-BASED PROMPT GENERATION
# =========================

def generate_prompts(mode_selection, **kwargs):
    """Generate prompts based on selected mode"""
    
    if mode_selection == "1":
        # STORY MODE - Enhanced narrative generation
        story_outline_prompt = f"""
        CRITICAL INSTRUCTIONS - READ CAREFULLY:
        Generate PRECISELY {kwargs['scene_count']} sequential story scenes for: "{kwargs['narrative_theme']}"
        
        MANDATORY REQUIREMENTS:
        • Output EXACTLY {kwargs['scene_count']} scenes - count and verify
        • Each scene MUST progress the narrative logically
        • NEVER conclude before the final scene
        • Maintain character and setting consistency throughout
        • Build dramatic tension progressively
        • Each scene: 1-2 clear, descriptive sentences
        • Format: "Scene X: [description]"
        • NO additional text, explanations, or comments
        • Ensure smooth transitions between scenes
        • Create coherent story arc from beginning to middle to end

        SCENE STRUCTURE EXAMPLE:
        Scene 1: Introduction of main characters and setting
        Scene 2: Initial conflict or challenge emerges
        Scene 3: Characters respond to the situation
        ...
        Scene {kwargs['scene_count']}: Climactic resolution or cliffhanger

        NOW GENERATE:
        """

        payload = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": "You are a master storyteller that creates perfectly structured narrative outlines with exact scene counts."},
                {"role": "user", "content": story_outline_prompt}
            ],
            "temperature": 0.7,
            "max_tokens": 4000
        }

    else:
        # CHARACTER MODE - Enhanced character variations
        character_prompt = f"""
        CRITICAL INSTRUCTIONS - READ CAREFULLY:
        Generate EXACTLY {kwargs['prompt_count']} distinct visual variations for character: "{kwargs['char_name']}"
        Character Profile: {kwargs['char_traits']}
        
        MANDATORY REQUIREMENTS:
        • Create PRECISELY {kwargs['prompt_count']} variations - count and verify
        • Each variation shows unique pose, setting, and mood
        • Include diverse: environments, lighting, camera angles
        • Show different emotional states and expressions
        • Vary compositions: close-up, full-body, action shots
        • Maintain consistent character appearance across all
        • Each variation: 1-2 vivid descriptive sentences
        • Format: "Variation X: [description]"
        • NO additional text or explanations

        VARIATION CATEGORIES TO COVER:
        - Different environments (indoor, outdoor, urban, natural)
        - Various emotional states (happy, serious, intense, relaxed)
        - Multiple action poses (standing, sitting, moving, resting)
        - Diverse lighting conditions (day, night, dramatic, soft)
        - Various camera perspectives (close-up, medium, long shot)

        NOW GENERATE:
        """

        payload = {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": "You are an expert character designer that creates diverse, consistent visual variations with exact counts."},
                {"role": "user", "content": character_prompt}
            ],
            "temperature": 0.75,
            "max_tokens": 4000
        }

    # API Execution
    print(f"\n🚀 Sending request to LLM Studio...")
    resp = requests.post(API_URL, headers={"Content-Type": "application/json"}, json=payload)
    
    if resp.status_code == 200:
        data = resp.json()
        generated_content = data["choices"][0]["message"]["content"].strip()
        print(f"✅ Successfully generated prompts")
        return generated_content
    else:
        print(f"❌ API Error: {resp.status_code}")
        return None

def parse_generated_content(content, mode, expected_count, char_name=None):
    """Parse and validate generated content with enhanced extraction"""
    
    if mode == "1":
        # Story mode parsing
        pattern = r"Scene\s*\d+\s*:.*?(?=\nScene\s*\d+|$)"
        scenes = re.findall(pattern, content, re.IGNORECASE | re.DOTALL)
        
        # Alternative parsing if regex fails
        if not scenes:
            lines = [line.strip() for line in content.split('\n') if line.strip()]
            scenes = [line for line in lines if re.match(r'Scene\s*\d+\s*:', line, re.IGNORECASE)]
        
        # Final fallback - split by numbered items
        if not scenes:
            scenes = [f"Scene {i+1}: {line.strip()}" for i, line in enumerate(content.split('\n')) 
                     if line.strip() and i < expected_count]
        
        # Ensure exact count with quality placeholders
        while len(scenes) < expected_count:
            missing_num = len(scenes) + 1
            scenes.append(f"Scene {missing_num}: The story progresses with compelling developments...")
        
        scenes = scenes[:expected_count]
        return scenes
        
    else:
        # Character mode parsing
        pattern = r"Variation\s*\d+\s*:.*?(?=\nVariation\s*\d+|$)"
        variations = re.findall(pattern, content, re.IGNORECASE | re.DOTALL)
        
        if not variations:
            lines = [line.strip() for line in content.split('\n') if line.strip()]
            variations = [line for line in lines if re.match(r'Variation\s*\d+\s*:', line, re.IGNORECASE)]
        
        if not variations:
            variations = [f"Variation {i+1}: {line.strip()}" for i, line in enumerate(content.split('\n')) 
                         if line.strip() and i < expected_count]
        
        while len(variations) < expected_count:
            missing_num = len(variations) + 1
            variations.append(f"Variation {missing_num}: {char_name} in a dynamic new pose with expressive lighting...")
        
        variations = variations[:expected_count]
        return variations

# Execute generation based on mode
print("\n" + "="*50)
if mode_selection == "1":
    generated_content = generate_prompts(mode_selection, 
                                       scene_count=scene_count, 
                                       narrative_theme=story_theme)
    if generated_content:
        scenes = parse_generated_content(generated_content, "1", scene_count)
        print(f"\n📖 Generated {len(scenes)} Story Scenes:")
        for i, scene in enumerate(scenes, 1):
            print(f"   {i}. {scene}")
            
else:
    generated_content = generate_prompts(mode_selection,
                                       prompt_count=scene_count,
                                       char_name=character_name,
                                       char_traits=character_description)
    if generated_content:
        variations = parse_generated_content(generated_content, "2", scene_count, character_name)
        print(f"\n👤 Generated {len(variations)} Character Variations:")
        for i, variation in enumerate(variations, 1):
            print(f"   {i}. {variation}")

print("="*50)

# =========================
# MODE-BASED SUMMARY GENERATION
# =========================

if mode_selection == "1":
    # Story Mode Summary
    summary_instruction = f"""
    Based on the following story scenes, generate a concise summary that captures the main narrative arc and key elements to help with prompt generation:
    
    {generated_content}
    
    Create a brief but comprehensive summary that highlights:
    - Main characters and their relationships
    - Key plot developments
    - Setting and atmosphere
    - Emotional tone and progression
    - Any important visual elements
    """

    summary_payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "You are a precise summarizer that extracts key narrative elements for visual storytelling."},
            {"role": "user", "content": summary_instruction}
        ],
        "temperature": 0.6,
        "max_tokens": 1000
    }

else:
    # Character Mode Summary
    summary_instruction = f"""
    Based on the following character variations, generate a concise summary that captures the character's essence and visual diversity to help with NSFW prompt generation:
    
    Character: {character_name}
    Description: {character_description}
    Variations: {generated_content}
    
    Create a brief but comprehensive summary that highlights:
    - Core character traits and appearance
    - Range of emotions and expressions shown
    - Variety of poses and settings
    - Key visual elements and style
    - Lighting and composition diversity
    """

    summary_payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "You are a character analyst that extracts key visual and personality traits for character generation."},
            {"role": "user", "content": summary_instruction}
        ],
        "temperature": 0.6,
        "max_tokens": 1000
    }

print("\n[*] Generating summary...")
resp = requests.post(API_URL, headers={"Content-Type": "application/json"}, json=summary_payload)
data = resp.json()

if mode_selection == "1":
    story_summary = data["choices"][0]["message"]["content"].strip()
    print(f"\n📖 Story Summary:\n{story_summary}")
else:
    character_summary = data["choices"][0]["message"]["content"].strip()
    print(f"\n👤 Character Summary:\n{character_summary}")

print("="*50)

# =========================
# CINEMATIC PROMPT GENERATION LOOP
# =========================

def generate_cinematic_system_prompt(mode):
    """Generate mode-specific system prompt for cinematic generation"""
    
    if mode == "1":
        return """
        You are a professional image prompt generator specialized in turning story scenes into detailed cinematic prompts.
        
        RULES FOR EVERY PROMPT:
        - Maintain narrative consistency and continuity
        - Describe characters with detailed physical features and proportions
        - Each prompt must be 6-8 sentences long, fully descriptive
        - Include: characters, poses, facial expressions, background, environment, lighting, composition
        - Use weighted emphasis (like 1.3) for important elements
        - Follow the exact JSON output format
        
        EXAMPLE OUTPUT FORMAT:
        [{"positive": "((masterpiece:1.3), (ultra-detailed:1.2), 8k, hyper-realistic, character description with detailed features, wearing specific attire, in a dynamic pose with expressive facial expression. The environment features detailed background elements with atmospheric lighting. Cinematic composition with specific camera angles and framing. Professional photography style with technical rendering details.)"}]
        
        Output ONLY valid JSON. Be precise and follow instructions strictly.
        """
    else:
        return """
        You are a professional character prompt generator specialized in creating diverse character visualizations.
        
        RULES FOR EVERY PROMPT:
        - Maintain character consistency across all variations
        - Describe character with detailed physical features, proportions, and attire
        - Each prompt must be 6-8 sentences long, fully descriptive  
        - Include: character details, different poses, facial expressions, environments, lighting, compositions
        - Use weighted emphasis (like 1.3) for important elements
        - Follow the exact JSON output format
        
        EXAMPLE OUTPUT FORMAT:
        [{"positive": "((masterpiece:1.3), (ultra-detailed:1.2), 8k, hyper-realistic, character description with detailed features, wearing specific attire, in a dynamic pose with expressive facial expression. The environment features detailed background elements with atmospheric lighting. Cinematic composition with specific camera angles and framing. Professional photography style with technical rendering details.)"}]
        
        Output ONLY valid JSON. Be precise and follow instructions strictly.
        """

all_cinematic_prompts = []
items = scenes if mode_selection == "1" else variations
item_type = "Scene" if mode_selection == "1" else "Variation"
total_items = scene_count
summary = story_summary if mode_selection == "1" else character_summary
theme = story_theme if mode_selection == "1" else f"{character_name} - {character_description}"

cinematic_system_prompt = generate_cinematic_system_prompt(mode_selection)

print(f"\n🎬 Generating {item_type.lower()} prompts...")

for i, item in enumerate(items):
    print(f"\n[*] Generating prompt for {item_type} {i+1}/{total_items}...")

    # Build context from previous prompts
    last_context = ""
    if len(all_cinematic_prompts) >= 2:
        last_context = (
            f"Previous prompts:\n"
            f"1. {all_cinematic_prompts[-2][0]['positive']}\n"
            f"2. {all_cinematic_prompts[-1][0]['positive']}\n"
        )

    # Create mode-specific instruction
    if mode_selection == "1":
        user_instruction = f"""
Story Summary: {summary}

{item_type} {i+1}/{total_items}: {item}

{last_context}

Create a detailed cinematic prompt for this story scene.
Maintain narrative consistency, describe characters and environments thoroughly.
Use weighted emphasis for important elements and follow all formatting rules.
"""
    else:
        user_instruction = f"""
Character Summary: {summary}

{item_type} {i+1}/{total_items}: {item}

{last_context}

Create a detailed character visualization prompt.
Maintain character consistency while showing this specific variation.
Use weighted emphasis for important elements and follow all formatting rules.
"""

    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": cinematic_system_prompt},
            {"role": "user", "content": theme},
            {"role": "user", "content": user_instruction}
        ],
        "temperature": 0.5,
        "max_tokens": 2000
    }

    # Retry loop with enhanced validation
    for attempt in range(MAX_RETRIES):
        try:
            resp = requests.post(API_URL, headers={"Content-Type": "application/json"}, json=payload)
            data = resp.json()
            content = data["choices"][0]["message"]["content"]

            # Extract JSON from response
            match = re.search(r"\[.*\]", content, re.DOTALL)
            if match:
                cinematic_prompt = json.loads(match.group())

                # Validate structure and content
                if (isinstance(cinematic_prompt, list) and 
                    len(cinematic_prompt) > 0 and 
                    isinstance(cinematic_prompt[0], dict) and 
                    "positive" in cinematic_prompt[0]):
                    
                    positive_text = cinematic_prompt[0]["positive"]
                    
                    # Quality checks
                    if len(positive_text) >= 100 and positive_text.count('.') >= 4:
                        all_cinematic_prompts.append(cinematic_prompt)
                        print(f"✅ {item_type} {i+1} prompt generated successfully.")
                        break
                    else:
                        print(f"⚠️ Prompt too short or simple (attempt {attempt+1}), retrying...")
                else:
                    print(f"❌ JSON structure unexpected (attempt {attempt+1}), retrying...")
            else:
                print(f"❌ Invalid format (attempt {attempt+1}), retrying...")

        except (json.JSONDecodeError, KeyError, requests.RequestException) as e:
            print(f"❌ Error in attempt {attempt+1}: {e}, retrying...")

        time.sleep(1)
    else:
        print(f"💥 Failed to generate prompt for {item_type} {i+1} after {MAX_RETRIES} attempts.")

print(f"\n✅ Successfully generated {len(all_cinematic_prompts)} {item_type.lower()} prompts!")

# =========================
# SAVE TO FILE
# =========================

os.makedirs(os.path.dirname(PROMPT_PATH), exist_ok=True)

# Prepare metadata for the saved file
output_data = {
    "metadata": {
        "mode": "story" if mode_selection == "1" else "character",
        "theme": story_theme if mode_selection == "1" else f"{character_name} - {character_description}",
        "total_prompts": len(all_cinematic_prompts),
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "summary": story_summary if mode_selection == "1" else character_summary
    },
    "prompts": all_cinematic_prompts
}

with open(PROMPT_PATH, "w", encoding="utf-8") as f:
    json.dump(output_data, f, indent=4, ensure_ascii=False)

print(f"\n✅ Successfully saved {len(all_cinematic_prompts)} {item_type.lower()} prompts to:")
print(f"📁 {PROMPT_PATH}")

# ---------------------------------------------------------
# LM STUDIO PROCESS MANAGEMENT
# ---------------------------------------------------------

def manage_lm_studio(action="check"):
    """
    Manage LM Studio processes - check, graceful shutdown, or force kill
    """
    print(f"\n🔍 Searching for LM Studio processes...")
    found_processes = []

    for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
        try:
            name = (proc.info['name'] or "").lower()
            cmdline = " ".join(proc.info['cmdline'] or []).lower()

            if "lm studio" in name or "lm studio" in cmdline:
                found_processes.append(proc)
                print(f"📍 Found LM Studio process (PID: {proc.info['pid']}, Name: {proc.info['name']})")

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    if not found_processes:
        print("✅ No LM Studio processes found.")
        return True

    if action == "check":
        return len(found_processes) > 0

    elif action == "shutdown":
        print("\n🔄 Attempting graceful shutdown of LM Studio...")
        success_count = 0
        
        for proc in found_processes:
            try:
                pid = proc.info['pid']
                
                # Kill child processes first
                parent = psutil.Process(pid)
                for child in parent.children(recursive=True):
                    try:
                        child.terminate()
                        print(f"  ⚡ Terminated child process {child.pid}")
                    except:
                        try:
                            child.kill()
                            print(f"  🔴 Killed child process {child.pid}")
                        except:
                            pass

                # Terminate parent process
                parent.terminate()
                print(f"⚡ Sent terminate signal to LM Studio (PID: {pid})")
                success_count += 1
                
            except Exception as e:
                print(f"❌ Error terminating process {proc.info['pid']}: {e}")

        # Wait for processes to close
        time.sleep(3)
        
        # Check if any processes remain
        remaining = []
        for proc in found_processes:
            try:
                if psutil.pid_exists(proc.info['pid']):
                    remaining.append(proc)
            except:
                pass

        if not remaining:
            print("✅ LM Studio closed gracefully.")
            return True
        else:
            print(f"⚠️ {len(remaining)} processes still running, forcing kill...")
            return False

    elif action == "kill":
        print("\n🔴 Force killing LM Studio processes...")
        for proc in found_processes:
            try:
                pid = proc.info['pid']
                # Kill entire process tree
                parent = psutil.Process(pid)
                for child in parent.children(recursive=True):
                    try:
                        child.kill()
                    except:
                        pass
                parent.kill()
                print(f"✅ Killed LM Studio process (PID: {pid})")
            except Exception as e:
                print(f"❌ Error killing process {proc.info['pid']}: {e}")
        
        print("✅ All LM Studio processes terminated.")
        return True

# Only manage LM Studio if prompts were successfully generated
if all_cinematic_prompts:
    print("\n" + "="*50)
    print("LM STUDIO MANAGEMENT")
    print("="*50)
    
    # First try graceful shutdown
    if manage_lm_studio("check"):
        if not manage_lm_studio("shutdown"):
            # If graceful failed, force kill
            manage_lm_studio("kill")
    else:
        print("✅ LM Studio was not running.")

print("\n" + "="*50)
print("🎉 SCRIPT COMPLETED SUCCESSFULLY!")
print("="*50)
print(f"📊 Summary:")
print(f"   • Mode: {'Story' if mode_selection == '1' else 'Character'}")
print(f"   • Prompts Generated: {len(all_cinematic_prompts)}")
print(f"   • Saved to: {PROMPT_PATH}")
print("="*50)
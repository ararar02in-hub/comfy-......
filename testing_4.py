import json
import requests
import time
import websocket
import threading
import random
import sys
from typing import Any, Tuple, Optional, List, Dict, Union

class ComfyUIAutomation:
    """ComfyUI Automation System with stability periods"""
    
    def __init__(self):
        self.config = self._load_config()
        self.state = self._init_state()
        self.ws_app = None
        self.ws_thread = None
        self.positive_node_id = None
        self.negative_node_id = None
        
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration settings"""
        return {
            "WORKFLOW_PATH": r"C:\AI\ComfyUI\workflows\sdxl.json",
            "PROMPT_PATH": r"C:\AI\ComfyUI\workflows\progressive_prompts.json",
            "API_URL": "http://127.0.0.1:8188/prompt",
            "WS_URL": "ws://127.0.0.1:8188/ws",
            "FAILSAFE_TIMEOUT": 300,
            "COOLDOWN_TIME": 30,
            "SEED_RANDOMIZATION": True,
            "WS_CONNECTION_TIMEOUT": 30,
            "STABILITY_PERIOD": 30  # Seconds to ignore WebSocket messages after sending prompt
        }
    
    def _init_state(self):
        """Initialize generation state"""
        class GenerationState:
            def __init__(self):
                self.generation_complete = threading.Event()
                self.ws_opened = threading.Event()
                self.current_prompt_id = None
                self.last_update_time = None
                self.fail_safe_triggered = False
                self.active_generation = False
                self.prompt_sent_time = None  # Track when prompt was sent
                self.in_stability_period = False  # Track if we're in stability period
        return GenerationState()
    
    # ==== WebSocket Handlers ====
    def _on_ws_open(self, ws):
        """WebSocket connection opened"""
        print("🔌 WebSocket connection established")
        self.state.ws_opened.set()
    
    def _on_ws_message(self, ws, message):
        """Handle WebSocket messages with stability period filtering"""
        try:
            msg = json.loads(message)
            if msg.get("type") != "progress_state":
                return
                
            data = msg.get("data", {})
            self.state.last_update_time = time.time()
            
            # Ignore messages during stability period after prompt send
            if (self.state.prompt_sent_time and 
                (time.time() - self.state.prompt_sent_time) < self.config["STABILITY_PERIOD"]):
                return
            
            # Only process if we have an active generation
            if not self.state.active_generation or not self.state.current_prompt_id:
                return
            
            nodes = data.get("nodes", {})
            relevant_nodes = [n for n in nodes.values() 
                            if n.get("prompt_id") == self.state.current_prompt_id]
            
            if relevant_nodes and all(n.get("state") == "finished" for n in relevant_nodes):
                if not self.state.generation_complete.is_set():
                    print("\n✅ Generation completed")
                    self.state.generation_complete.set()
                    self.state.active_generation = False
                    
        except json.JSONDecodeError:
            pass
    
    def _on_ws_error(self, ws, error):
        """WebSocket error handler"""
        print(f"❌ WebSocket Error: {error}")
    
    def _on_ws_close(self, ws, close_status_code, close_msg):
        """WebSocket connection closed"""
        print(f"ℹ️ WebSocket closed: {close_status_code}")
        self.state.ws_opened.clear()
    
    # ==== Enhanced Prompt Handling ====
    def load_prompts(self) -> List[Dict[str, str]]:
        """Load and validate prompts with support for multiple formats"""
        try:
            with open(self.config["PROMPT_PATH"], "r", encoding="utf-8") as f:
                raw_data = json.load(f)
            
            print(f"📁 Raw data type: {type(raw_data)}")
            
            # Extract prompts based on structure
            prompts = self._extract_prompts_from_structure(raw_data)
            
            if not prompts:
                raise ValueError("No prompts could be extracted from the file")
            
            # Process and validate prompts
            processed_prompts = self._process_prompts(prompts)
            
            if not processed_prompts:
                raise ValueError("No valid prompts after processing")
                
            print(f"✅ Successfully loaded {len(processed_prompts)} prompts")
            return processed_prompts
            
        except FileNotFoundError:
            raise FileNotFoundError(f"Prompt file not found: {self.config['PROMPT_PATH']}")
        except json.JSONDecodeError as e:
            raise ValueError(f"Invalid JSON in prompt file: {e}")
        except Exception as e:
            raise ValueError(f"Error loading prompts: {e}")
    
    def _extract_prompts_from_structure(self, raw_data: Any) -> List[Any]:
        """Extract prompts from various file structures"""
        
        # Case 1: Direct prompts array
        if isinstance(raw_data, list):
            print("📋 Detected direct prompts array")
            return raw_data
        
        # Case 2: Metadata wrapper with prompts array
        if isinstance(raw_data, dict) and "prompts" in raw_data:
            print("📋 Detected metadata wrapper with prompts")
            prompts = raw_data["prompts"]
            if isinstance(prompts, list):
                return prompts
            else:
                raise ValueError("'prompts' field is not a list")
        
        # Case 3: Single prompt object
        if isinstance(raw_data, (dict, str)):
            print("📋 Detected single prompt")
            return [raw_data]
        
        # Case 4: Nested structure (list of lists)
        if isinstance(raw_data, list) and raw_data and isinstance(raw_data[0], list):
            print("📋 Detected nested list structure - flattening")
            flattened = []
            for item in raw_data:
                if isinstance(item, list):
                    flattened.extend(item)
                else:
                    flattened.append(item)
            return flattened
        
        raise ValueError(f"Unsupported prompt file structure: {type(raw_data)}")
    
    def _process_prompts(self, prompts: List[Any]) -> List[Dict[str, str]]:
        """Process and validate individual prompts"""
        processed = []
        
        for idx, raw_prompt in enumerate(prompts, 1):
            try:
                pos, neg = self._extract_prompt_text(raw_prompt)
                
                if not pos:
                    print(f"⚠️ Skipping prompt {idx}: No positive text found")
                    print(f"   Prompt structure: {type(raw_prompt)} - {str(raw_prompt)[:100]}...")
                    continue
                
                processed.append({
                    "positive": str(pos),
                    "negative": str(neg) if neg else None
                })
                print(f"   ✅ Prompt {idx}: Valid")
                
            except Exception as e:
                print(f"⚠️ Skipping prompt {idx} due to error: {e}")
                continue
        
        return processed
    
    def _extract_prompt_text(self, entry: Any) -> Tuple[Optional[str], Optional[str]]:
        """Extract positive and negative text from any prompt structure"""
        
        # Direct string
        if isinstance(entry, str):
            return entry, None
        
        # Dictionary with standard keys
        if isinstance(entry, dict):
            # Try common positive keys
            pos_keys = ["positive", "prompt", "text", "input", "content"]
            for key in pos_keys:
                if key in entry and entry[key]:
                    pos = entry[key]
                    neg = entry.get("negative") or entry.get("neg")
                    return str(pos), str(neg) if neg else None
            
            # Try to extract from nested structures
            return self._extract_from_nested_dict(entry)
        
        # List of items - take first valid one
        if isinstance(entry, list):
            for item in entry:
                pos, neg = self._extract_prompt_text(item)
                if pos:
                    return pos, neg
            return None, None
        
        # Fallback: convert to string
        return str(entry), None
    
    def _extract_from_nested_dict(self, entry: Dict) -> Tuple[Optional[str], Optional[str]]:
        """Extract prompts from nested dictionary structures"""
        # Check if it's a list wrapper: [{"positive": "text"}]
        for key, value in entry.items():
            if isinstance(value, list) and value:
                first_item = value[0]
                if isinstance(first_item, dict):
                    return self._extract_prompt_text(first_item)
            elif isinstance(value, dict):
                result = self._extract_prompt_text(value)
                if result[0]:
                    return result
            elif isinstance(value, str) and value.strip():
                return value, None
        
        return None, None
    
    # ==== Comprehensive Node Management ====
    def discover_all_nodes(self, workflow_data: dict) -> Dict[str, List[tuple]]:
        """Discover ALL nodes in the workflow"""
        nodes_by_type = {}
        
        for node_id, node_data in workflow_data.items():
            # Skip if it's metadata or system fields
            if node_id.startswith('_') or not isinstance(node_data, dict):
                continue
                
            class_type = node_data.get("class_type", "Unknown")
            meta = node_data.get("_meta", {})
            title = meta.get("title", f"Untitled ({node_id})")
            
            if class_type not in nodes_by_type:
                nodes_by_type[class_type] = []
            
            nodes_by_type[class_type].append((node_id, title, class_type))
        
        return nodes_by_type

    def display_comprehensive_node_menu(self, nodes_by_type: Dict[str, List[tuple]]):
        """Display ALL nodes in organized categories"""
        print("\n" + "="*60)
        print("📋 COMPREHENSIVE NODE SELECTION")
        print("="*60)
        
        # Priority node types (show first for convenience)
        priority_types = ["CLIPTextEncode", "KSampler", "Seed", "Text", "String", "Primitive"]
        
        all_nodes = []
        display_count = 0
        
        # Show priority types first
        for node_type in priority_types:
            if node_type in nodes_by_type:
                print(f"\n🎯 {node_type} Nodes:")
                for node_id, title, class_type in nodes_by_type[node_type]:
                    display_count += 1
                    all_nodes.append((node_id, title, class_type))
                    print(f"   {display_count}. {title} (Type: {class_type}, ID: {node_id})")
        
        # Show all other node types
        other_types = [t for t in nodes_by_type.keys() if t not in priority_types]
        for node_type in sorted(other_types):
            print(f"\n📦 {node_type} Nodes:")
            for node_id, title, class_type in nodes_by_type[node_type]:
                display_count += 1
                all_nodes.append((node_id, title, class_type))
                print(f"   {display_count}. {title} (Type: {class_type}, ID: {node_id})")
        
        return all_nodes

    def select_node_comprehensive(self, nodes_by_type: Dict[str, List[tuple]], purpose: str) -> str:
        """Interactive node selection from ALL available nodes"""
        all_nodes = self.display_comprehensive_node_menu(nodes_by_type)
        
        if not all_nodes:
            raise ValueError("No nodes found in workflow!")
        
        while True:
            try:
                choice = input(f"\n🔍 Select {purpose} node (enter number 1-{len(all_nodes)}): ").strip()
                
                if not choice.isdigit():
                    print("❌ Please enter a valid number")
                    continue
                
                idx = int(choice) - 1
                if 0 <= idx < len(all_nodes):
                    node_id, title, class_type = all_nodes[idx]
                    print(f"✅ Selected: '{title}' (Type: {class_type}, ID: {node_id})")
                    return node_id
                else:
                    print(f"❌ Please enter a number between 1 and {len(all_nodes)}")
                    
            except KeyboardInterrupt:
                print("\n⚠️ Selection cancelled by user")
                raise
            except Exception as e:
                print(f"❌ Selection error: {e}")
    
    def load_workflow(self) -> dict:
        """Load workflow template"""
        try:
            with open(self.config["WORKFLOW_PATH"], "r", encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            raise FileNotFoundError(f"Workflow file not found: {self.config['WORKFLOW_PATH']}")
        except json.JSONDecodeError:
            raise ValueError(f"Invalid JSON in workflow file: {self.config['WORKFLOW_PATH']}")
    
    def prepare_workflow(self, workflow_data: dict, positive_text: str, negative_text: str = None) -> dict:
        """Prepare workflow for generation with prompts and seeds"""
        # Set positive prompt
        if self.positive_node_id:
            self._set_node_input(workflow_data, self.positive_node_id, positive_text)
            print(f"✅ Positive prompt set in node: {self.positive_node_id}")
        
        # Set negative prompt if provided
        if negative_text and self.negative_node_id:
            self._set_node_input(workflow_data, self.negative_node_id, negative_text)
            print(f"✅ Negative prompt set in node: {self.negative_node_id}")
        
        # Update seeds if enabled
        if self.config["SEED_RANDOMIZATION"]:
            self._update_seeds(workflow_data)
        
        return workflow_data
    
    def _set_node_input(self, workflow_data: dict, node_id: str, text: str) -> bool:
        """Set text input for a node"""
        node = None
        for key in workflow_data.keys():
            if str(key) == str(node_id):
                node = workflow_data[key]
                break
        
        if not node:
            return False
        
        inputs = node.setdefault("inputs", {})
        for key in ("text", "prompt", "string", "input"):
            if key in inputs:
                inputs[key] = str(text)
                return True
        
        # Fallback
        inputs["text"] = str(text)
        return True
    
    def _update_seeds(self, workflow_data: dict):
        """Update all seed nodes with unique random seeds"""
        seed_nodes = [node for node in workflow_data.values() 
                     if node.get("class_type") == "Seed"]
        
        used_seeds = set()
        for node in seed_nodes:
            new_seed = self._generate_unique_seed(used_seeds)
            inputs = node.get("inputs", {})
            inputs["value"] = new_seed
            print(f"🎲 Updated seed: {new_seed}")
    
    def _generate_unique_seed(self, used_seeds: set) -> int:
        """Generate unique seed not in used_seeds"""
        while True:
            seed = random.randint(0, 2147483647)
            if seed not in used_seeds:
                used_seeds.add(seed)
                return seed
    
    # ==== Generation Execution ====
    def initialize_generation(self):
        """Initialize state for new generation"""
        self.state.generation_complete.clear()
        self.state.current_prompt_id = None
        self.state.last_update_time = time.time()
        self.state.fail_safe_triggered = False
        self.state.active_generation = True
        self.state.prompt_sent_time = None
    
    def send_prompt(self, prompt_obj: dict) -> bool:
        """Send single prompt and wait for completion"""
        self.initialize_generation()
        
        try:
            # Load and prepare workflow
            workflow_data = self.load_workflow()
            positive_text = prompt_obj.get("positive")
            negative_text = prompt_obj.get("negative")
            
            if not positive_text:
                print("❌ No positive text found - skipping")
                return False
            
            workflow_data = self.prepare_workflow(workflow_data, positive_text, negative_text)
            
            # Display prompt preview
            print(f"📝 Positive: {positive_text[:120]}...")
            if negative_text:
                print(f"📝 Negative: {negative_text[:120]}...")
            
            # Send to API
            response = requests.post(self.config["API_URL"], 
                                   json={"prompt": workflow_data}, 
                                   timeout=30)
            
            if response.status_code != 200:
                print(f"❌ API error {response.status_code}: {response.text}")
                return False
            
            result = response.json()
            self.state.current_prompt_id = result.get("prompt_id")
            
            # Set the time when prompt was sent for stability period
            self.state.prompt_sent_time = time.time()
            print(f"🚀 Generation started (ID: {self.state.current_prompt_id})")
            print(f"⏳ Stability period: {self.config['STABILITY_PERIOD']}s (ignoring WebSocket messages)")
            
            return self._wait_for_completion()
            
        except requests.exceptions.Timeout:
            print("❌ API request timed out")
            return False
        except requests.exceptions.ConnectionError:
            print("❌ Cannot connect to ComfyUI server")
            return False
        except Exception as e:
            print(f"❌ Unexpected error: {e}")
            return False
    
    def _wait_for_completion(self) -> bool:
        """Wait for generation completion with progress tracking"""
        print("⏳ Monitoring generation...")
        start_time = time.time()
        
        try:
            while not self.state.generation_complete.is_set():
                current_time = time.time()
                elapsed = current_time - start_time
                
                # Check if we're still in stability period
                if (self.state.prompt_sent_time and 
                    (current_time - self.state.prompt_sent_time) < self.config["STABILITY_PERIOD"]):
                    remaining_stability = max(0, self.config["STABILITY_PERIOD"] - (current_time - self.state.prompt_sent_time))
                    sys.stdout.write(f"\r🛡️ Stability period: {remaining_stability:.1f}s remaining...")
                    sys.stdout.flush()
                    time.sleep(0.5)
                    continue
                
                # Check fail-safe
                if elapsed >= self.config["FAILSAFE_TIMEOUT"]:
                    if not self.state.fail_safe_triggered:
                        print(f"\n⚠️ Fail-safe triggered after {self.config['FAILSAFE_TIMEOUT']//60}min")
                        self.state.fail_safe_triggered = True
                        self.state.generation_complete.set()
                    break
                
                # Update progress display
                remaining = max(0, self.config["FAILSAFE_TIMEOUT"] - int(elapsed))
                sys.stdout.write(f"\r🕒 Elapsed: {int(elapsed//60)}:{int(elapsed%60):02d} | "
                               f"Fail-safe: {remaining//60}:{remaining%60:02d}")
                sys.stdout.flush()
                
                time.sleep(0.5)
            
            sys.stdout.write("\r" + " " * 80 + "\r")
            
            if self.state.fail_safe_triggered:
                print("❌ Generation failed - timeout")
                return False
            else:
                print("✅ Generation completed")
                return True
                
        except KeyboardInterrupt:
            print("\n⚠️ Generation interrupted by user")
            return False
    
    def execute_cooldown(self):
        """Execute cooldown period"""
        if self.config["COOLDOWN_TIME"] <= 0:
            return
        
        print(f"🕒 Cooling down for {self.config['COOLDOWN_TIME']}s...")
        for remaining in range(self.config["COOLDOWN_TIME"], 0, -1):
            sys.stdout.write(f"\r⏰ {remaining}s remaining...")
            sys.stdout.flush()
            time.sleep(1)
        
        sys.stdout.write("\r" + " " * 30 + "\r")
        print("✅ Cooldown complete")
    
    def setup_nodes(self, workflow_data: dict, prompts: List[dict]):
        """Setup nodes for the session using comprehensive node discovery"""
        nodes_by_type = self.discover_all_nodes(workflow_data)
        
        print("\n" + "="*60)
        print("🔧 NODE SETUP - Select from ALL available nodes")
        print("="*60)
        
        # Select positive node from ALL nodes
        self.positive_node_id = self.select_node_comprehensive(nodes_by_type, "positive prompt")
        
        # Check if we need negative node
        has_negative = any(p.get("negative") for p in prompts)
        if has_negative:
            self.negative_node_id = self.select_node_comprehensive(nodes_by_type, "negative prompt")
        else:
            self.negative_node_id = None
            print("ℹ️ No negative prompts - skipping negative node")
    
    def process_prompts(self, prompts: List[dict]):
        """Process all prompts sequentially"""
        print("\n" + "="*60)
        print("🎬 STARTING GENERATION SESSION")
        print("="*60)
        
        successful = 0
        total = len(prompts)
        
        for idx, prompt in enumerate(prompts, 1):
            print(f"\n🔄 Processing Prompt {idx}/{total}")
            
            if self.send_prompt(prompt):
                successful += 1
            
            # Cooldown between prompts (except after last one)
            if idx < total:
                self.execute_cooldown()
        
        # Session summary
        print("\n" + "="*60)
        print("📊 SESSION SUMMARY")
        print("="*60)
        print(f"✅ Successful: {successful}/{total}")
        print(f"❌ Failed: {total - successful}")
        if total > 0:
            print(f"📈 Success rate: {(successful/total)*100:.1f}%")
        print("🎉 Session completed!")
    
    def start_websocket(self):
        """Start WebSocket connection"""
        self.ws_app = websocket.WebSocketApp(
            self.config["WS_URL"],
            on_open=self._on_ws_open,
            on_message=self._on_ws_message,
            on_error=self._on_ws_error,
            on_close=self._on_ws_close
        )
        
        self.ws_thread = threading.Thread(target=self.ws_app.run_forever, daemon=True)
        self.ws_thread.start()
        
        print("⏳ Connecting to WebSocket...")
        if not self.state.ws_opened.wait(timeout=self.config["WS_CONNECTION_TIMEOUT"]):
            raise TimeoutError("WebSocket connection timeout - check ComfyUI server")
        
        print("✅ WebSocket connected")
    
    def run(self):
        """Main execution method"""
        print("🚀 ComfyUI Automation System")
        print("=" * 50)
        
        try:
            # Initialize connections
            self.start_websocket()
            
            # Load and validate data
            prompts = self.load_prompts()
            workflow_data = self.load_workflow()
            
            # Setup nodes
            self.setup_nodes(workflow_data, prompts)
            
            # Process prompts
            self.process_prompts(prompts)
            
        except KeyboardInterrupt:
            print("\n\n⚠️ Script interrupted by user")
        except Exception as e:
            print(f"\n❌ Fatal error: {e}")
            print("💡 Debug info:")
            print(f"   - Workflow path: {self.config['WORKFLOW_PATH']}")
            print(f"   - Prompt path: {self.config['PROMPT_PATH']}")
            print(f"   - API URL: {self.config['API_URL']}")
            sys.exit(1)
        finally:
            self.cleanup()
    
    def cleanup(self):
        """Cleanup resources"""
        if self.ws_app:
            self.ws_app.close()
        print("\n👋 Automation completed")

# ==== MAIN EXECUTION ====
if __name__ == "__main__":
    automation = ComfyUIAutomation()
    automation.run()
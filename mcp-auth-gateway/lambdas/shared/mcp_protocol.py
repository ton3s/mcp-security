import json
from typing import Dict, Any, Optional, List
from enum import Enum

class MCPMethod(Enum):
    INITIALIZE = "initialize"
    INITIALIZED = "notifications/initialized"
    LIST_TOOLS = "tools/list"
    CALL_TOOL = "tools/call"
    LIST_PROMPTS = "prompts/list"
    GET_PROMPT = "prompts/get"
    LIST_RESOURCES = "resources/list"
    READ_RESOURCE = "resources/read"
    COMPLETION = "completion/complete"
    PING = "ping"

class MCPProtocol:
    VERSION = "2024-11-05"
    
    @staticmethod
    def create_response(request_id: Any, result: Any = None, error: Any = None) -> Dict[str, Any]:
        response = {
            "jsonrpc": "2.0",
            "id": request_id
        }
        
        if error is not None:
            response["error"] = error
        else:
            response["result"] = result
        
        return response
    
    @staticmethod
    def create_error(code: int, message: str, data: Optional[Any] = None) -> Dict[str, Any]:
        error = {
            "code": code,
            "message": message
        }
        if data is not None:
            error["data"] = data
        return error
    
    @staticmethod
    def parse_request(body: str) -> Tuple[bool, Optional[Dict[str, Any]], Optional[str]]:
        try:
            request = json.loads(body)
            
            if not isinstance(request, dict):
                return False, None, "Request must be a JSON object"
            
            if request.get("jsonrpc") != "2.0":
                return False, None, "Invalid JSON-RPC version"
            
            if "method" not in request:
                return False, None, "Missing method"
            
            return True, request, None
        except json.JSONDecodeError as e:
            return False, None, f"Invalid JSON: {str(e)}"
    
    @staticmethod
    def create_initialize_response(
        server_name: str,
        server_version: str,
        capabilities: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        return {
            "protocolVersion": MCPProtocol.VERSION,
            "capabilities": capabilities or {
                "tools": {},
                "prompts": {},
                "resources": {}
            },
            "serverInfo": {
                "name": server_name,
                "version": server_version
            }
        }
    
    @staticmethod
    def create_tools_list_response(tools: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {"tools": tools}
    
    @staticmethod
    def create_tool_call_response(content: List[Dict[str, Any]], is_error: bool = False) -> Dict[str, Any]:
        return {
            "content": content,
            "isError": is_error
        }
    
    @staticmethod
    def create_prompts_list_response(prompts: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {"prompts": prompts}
    
    @staticmethod
    def create_prompt_response(messages: List[Dict[str, Any]], description: Optional[str] = None) -> Dict[str, Any]:
        response = {"messages": messages}
        if description:
            response["description"] = description
        return response
    
    @staticmethod
    def create_resources_list_response(resources: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {"resources": resources}
    
    @staticmethod
    def create_resource_response(contents: List[Dict[str, Any]]) -> Dict[str, Any]:
        return {"contents": contents}
    
    @staticmethod
    def create_text_content(text: str) -> Dict[str, Any]:
        return {
            "type": "text",
            "text": text
        }
    
    @staticmethod
    def create_image_content(data: str, mime_type: str) -> Dict[str, Any]:
        return {
            "type": "image",
            "data": data,
            "mimeType": mime_type
        }
    
    @staticmethod
    def create_resource(uri: str, name: str, description: Optional[str] = None, mime_type: Optional[str] = None) -> Dict[str, Any]:
        resource = {
            "uri": uri,
            "name": name
        }
        if description:
            resource["description"] = description
        if mime_type:
            resource["mimeType"] = mime_type
        return resource
    
    @staticmethod
    def create_tool(name: str, description: str, input_schema: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "name": name,
            "description": description,
            "inputSchema": input_schema
        }
    
    @staticmethod
    def create_prompt(name: str, description: str, arguments: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
        prompt = {
            "name": name,
            "description": description
        }
        if arguments:
            prompt["arguments"] = arguments
        return prompt
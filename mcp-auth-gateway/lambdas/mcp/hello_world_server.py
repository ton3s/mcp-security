import json
import os
import sys
from typing import Dict, Any, List
from datetime import datetime

sys.path.append('/opt/python')
from auth_utils import AuthUtils
from mcp_protocol import MCPProtocol, MCPMethod

auth_utils = AuthUtils()

class HelloWorldMCPServer:
    """
    MCP-compliant hello world server following JSON-RPC 2.0.
    This server is secured by our OAuth/OIDC authentication gateway.
    """
    
    def __init__(self):
        self.server_name = "hello-world-mcp"
        self.server_version = "1.0.0"
        self.initialized = False
        self.client_info = {}
    
    def handle_initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle the initialize method"""
        protocol_version = params.get('protocolVersion', '')
        capabilities = params.get('capabilities', {})
        client_info = params.get('clientInfo', {})
        
        # Store client info
        self.client_info = client_info
        self.initialized = True
        
        # Return server capabilities
        return MCPProtocol.create_initialize_response(
            self.server_name,
            self.server_version,
            {
                "tools": {
                    "listChanged": True
                },
                "prompts": {
                    "listChanged": True
                },
                "resources": {
                    "subscribe": True,
                    "listChanged": True
                }
            }
        )
    
    def handle_tools_list(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """List available tools"""
        tools = [
            MCPProtocol.create_tool(
                "hello",
                "Says hello to a name",
                {
                    "type": "object",
                    "properties": {
                        "name": {
                            "type": "string",
                            "description": "The name to greet"
                        }
                    },
                    "required": ["name"]
                }
            ),
            MCPProtocol.create_tool(
                "get_time",
                "Gets the current time",
                {
                    "type": "object",
                    "properties": {}
                }
            ),
            MCPProtocol.create_tool(
                "echo",
                "Echoes back the input message",
                {
                    "type": "object",
                    "properties": {
                        "message": {
                            "type": "string",
                            "description": "The message to echo"
                        }
                    },
                    "required": ["message"]
                }
            )
        ]
        
        return MCPProtocol.create_tools_list_response(tools)
    
    def handle_tool_call(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool"""
        tool_name = params.get('name', '')
        arguments = params.get('arguments', {})
        
        if tool_name == 'hello':
            name = arguments.get('name', 'World')
            content = [
                MCPProtocol.create_text_content(f"Hello, {name}! This is a secure MCP server.")
            ]
            return MCPProtocol.create_tool_call_response(content)
        
        elif tool_name == 'get_time':
            current_time = datetime.utcnow().isoformat() + 'Z'
            content = [
                MCPProtocol.create_text_content(f"Current time: {current_time}")
            ]
            return MCPProtocol.create_tool_call_response(content)
        
        elif tool_name == 'echo':
            message = arguments.get('message', '')
            content = [
                MCPProtocol.create_text_content(f"Echo: {message}")
            ]
            return MCPProtocol.create_tool_call_response(content)
        
        else:
            content = [
                MCPProtocol.create_text_content(f"Unknown tool: {tool_name}")
            ]
            return MCPProtocol.create_tool_call_response(content, is_error=True)
    
    def handle_prompts_list(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """List available prompts"""
        prompts = [
            MCPProtocol.create_prompt(
                "greeting",
                "Generate a greeting message",
                [
                    {
                        "name": "language",
                        "description": "The language for the greeting",
                        "required": False
                    }
                ]
            ),
            MCPProtocol.create_prompt(
                "story",
                "Generate a short story",
                [
                    {
                        "name": "topic",
                        "description": "The topic of the story",
                        "required": True
                    },
                    {
                        "name": "length",
                        "description": "The length of the story (short, medium, long)",
                        "required": False
                    }
                ]
            )
        ]
        
        return MCPProtocol.create_prompts_list_response(prompts)
    
    def handle_prompt_get(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Get a specific prompt"""
        prompt_name = params.get('name', '')
        arguments = params.get('arguments', {})
        
        if prompt_name == 'greeting':
            language = arguments.get('language', 'English')
            messages = [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": f"Generate a friendly greeting in {language}"
                    }
                }
            ]
            return MCPProtocol.create_prompt_response(messages, f"Greeting in {language}")
        
        elif prompt_name == 'story':
            topic = arguments.get('topic', 'adventure')
            length = arguments.get('length', 'short')
            messages = [
                {
                    "role": "user",
                    "content": {
                        "type": "text",
                        "text": f"Write a {length} story about {topic}"
                    }
                }
            ]
            return MCPProtocol.create_prompt_response(messages, f"{length.capitalize()} story about {topic}")
        
        else:
            return None
    
    def handle_resources_list(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """List available resources"""
        resources = [
            MCPProtocol.create_resource(
                "file://hello.txt",
                "Hello World File",
                "A simple hello world text file",
                "text/plain"
            ),
            MCPProtocol.create_resource(
                "https://api.example.com/data",
                "API Data",
                "Sample API data endpoint",
                "application/json"
            )
        ]
        
        return MCPProtocol.create_resources_list_response(resources)
    
    def handle_resource_read(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Read a specific resource"""
        uri = params.get('uri', '')
        
        if uri == 'file://hello.txt':
            contents = [
                {
                    "uri": uri,
                    "mimeType": "text/plain",
                    "text": "Hello, World! This is a secure MCP resource."
                }
            ]
            return MCPProtocol.create_resource_response(contents)
        
        elif uri == 'https://api.example.com/data':
            contents = [
                {
                    "uri": uri,
                    "mimeType": "application/json",
                    "text": json.dumps({
                        "message": "This is sample API data",
                        "timestamp": datetime.utcnow().isoformat() + 'Z',
                        "secure": True
                    })
                }
            ]
            return MCPProtocol.create_resource_response(contents)
        
        else:
            return None
    
    def handle_ping(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle ping request"""
        return {}  # Empty response for ping


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Main Lambda handler for the MCP hello world server.
    This server is protected by our OAuth/OIDC authentication gateway.
    """
    
    try:
        # STEP 1: Validate authorization token
        headers = event.get('headers', {})
        is_valid, claims = auth_utils.validate_bearer_token(headers)
        
        if not is_valid:
            # Return 401 with proper WWW-Authenticate header
            return {
                'statusCode': 401,
                'body': json.dumps({
                    'jsonrpc': '2.0',
                    'error': {
                        'code': -32001,
                        'message': 'Unauthorized',
                        'data': 'Invalid or missing authorization token'
                    }
                }),
                'headers': {
                    'Content-Type': 'application/json',
                    'WWW-Authenticate': auth_utils.create_www_authenticate_header(
                        os.environ.get('API_GATEWAY_URL', 'api.example.com'),
                        'invalid_token'
                    )
                }
            }
        
        # STEP 2: Parse MCP request
        body = event.get('body', '{}')
        if event.get('isBase64Encoded'):
            import base64
            body = base64.b64decode(body).decode('utf-8')
        
        is_valid_request, request, error_msg = MCPProtocol.parse_request(body)
        
        if not is_valid_request:
            return {
                'statusCode': 400,
                'body': json.dumps(
                    MCPProtocol.create_response(
                        request.get('id') if request else None,
                        error=MCPProtocol.create_error(-32700, error_msg)
                    )
                ),
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        # STEP 3: Create server instance
        server = HelloWorldMCPServer()
        
        # STEP 4: Handle MCP methods
        method = request.get('method', '')
        params = request.get('params', {})
        request_id = request.get('id')
        
        result = None
        error = None
        
        # Route to appropriate handler
        if method == MCPMethod.INITIALIZE.value:
            result = server.handle_initialize(params)
        
        elif method == MCPMethod.LIST_TOOLS.value:
            if not server.initialized:
                error = MCPProtocol.create_error(-32002, "Server not initialized")
            else:
                result = server.handle_tools_list(params)
        
        elif method == MCPMethod.CALL_TOOL.value:
            if not server.initialized:
                error = MCPProtocol.create_error(-32002, "Server not initialized")
            else:
                result = server.handle_tool_call(params)
        
        elif method == MCPMethod.LIST_PROMPTS.value:
            if not server.initialized:
                error = MCPProtocol.create_error(-32002, "Server not initialized")
            else:
                result = server.handle_prompts_list(params)
        
        elif method == MCPMethod.GET_PROMPT.value:
            if not server.initialized:
                error = MCPProtocol.create_error(-32002, "Server not initialized")
            else:
                result = server.handle_prompt_get(params)
                if result is None:
                    error = MCPProtocol.create_error(-32602, "Prompt not found")
        
        elif method == MCPMethod.LIST_RESOURCES.value:
            if not server.initialized:
                error = MCPProtocol.create_error(-32002, "Server not initialized")
            else:
                result = server.handle_resources_list(params)
        
        elif method == MCPMethod.READ_RESOURCE.value:
            if not server.initialized:
                error = MCPProtocol.create_error(-32002, "Server not initialized")
            else:
                result = server.handle_resource_read(params)
                if result is None:
                    error = MCPProtocol.create_error(-32602, "Resource not found")
        
        elif method == MCPMethod.PING.value:
            result = server.handle_ping(params)
        
        elif method == MCPMethod.INITIALIZED.value:
            # This is a notification, no response needed
            return {
                'statusCode': 200,
                'headers': {
                    'Content-Type': 'application/json'
                }
            }
        
        else:
            error = MCPProtocol.create_error(-32601, f"Method not found: {method}")
        
        # STEP 5: Create and return response
        response = MCPProtocol.create_response(request_id, result, error)
        
        return {
            'statusCode': 200,
            'body': json.dumps(response),
            'headers': {
                'Content-Type': 'application/json',
                'X-MCP-Version': MCPProtocol.VERSION,
                'X-Client-ID': claims.get('client_id', ''),
                'X-Session-ID': claims.get('session_id', '')
            }
        }
        
    except Exception as e:
        print(f"Error in MCP server handler: {str(e)}")
        return {
            'statusCode': 500,
            'body': json.dumps(
                MCPProtocol.create_response(
                    None,
                    error=MCPProtocol.create_error(-32603, "Internal error")
                )
            ),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
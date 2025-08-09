import json
import os
import sys
import requests
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from functools import wraps
import base64

sys.path.append('/opt/python')
from auth_utils import AuthUtils
from mcp_protocol import MCPProtocol, MCPMethod

auth_utils = AuthUtils()


class OBOTokenManager:
    """
    Manages OBO tokens for downstream API calls from MCP servers
    """
    
    def __init__(self, client_id: str, client_secret: str):
        self.client_id = client_id
        self.client_secret = client_secret
        self.api_gateway_url = os.environ.get('API_GATEWAY_URL')
        self.token_cache = {}
        
    def get_downstream_token(self, user_token: str, 
                            target_resource: str, 
                            scopes: str) -> str:
        """
        Exchange user token for downstream API token using OBO
        """
        cache_key = f"{user_token[:20]}:{target_resource}:{scopes}"
        
        # Check cache
        if cache_key in self.token_cache:
            cached = self.token_cache[cache_key]
            if cached['expires_at'] > datetime.utcnow():
                return cached['token']
        
        # Request new token via OBO
        obo_response = requests.post(
            f"{self.api_gateway_url}/oauth/token/obo",
            data={
                'grant_type': 'urn:ietf:params:oauth:grant-type:jwt-bearer',
                'client_id': self.client_id,
                'client_secret': self.client_secret,
                'assertion': user_token,
                'scope': scopes,
                'resource': target_resource,
                'requested_token_use': 'on_behalf_of'
            },
            headers={'Content-Type': 'application/x-www-form-urlencoded'},
            timeout=30
        )
        
        if obo_response.status_code != 200:
            error_data = obo_response.json() if obo_response.text else {}
            raise Exception(f"OBO token exchange failed: {error_data.get('error_description', obo_response.text)}")
        
        token_data = obo_response.json()
        
        # Cache the token
        self.token_cache[cache_key] = {
            'token': token_data['access_token'],
            'expires_at': datetime.utcnow() + timedelta(
                seconds=token_data.get('expires_in', 3600) - 300  # Expire 5 minutes early
            )
        }
        
        return token_data['access_token']


def requires_downstream_access(resource: str, scopes: str):
    """
    Decorator for MCP methods that need downstream API access via OBO
    """
    def decorator(func):
        @wraps(func)
        def wrapper(self, event, context, *args, **kwargs):
            # Extract user token from request
            headers = event.get('headers', {})
            auth_header = headers.get('authorization', headers.get('Authorization', ''))
            
            if not auth_header.startswith('Bearer '):
                raise ValueError("No bearer token found in request")
            
            user_token = auth_header[7:]
            
            # Get OBO token for downstream resource
            obo_manager = OBOTokenManager(
                client_id=os.environ.get('CLIENT_ID'),
                client_secret=os.environ.get('CLIENT_SECRET')
            )
            
            try:
                downstream_token = obo_manager.get_downstream_token(
                    user_token=user_token,
                    target_resource=resource,
                    scopes=scopes
                )
                
                # Add downstream token to context
                if not hasattr(context, 'downstream_tokens'):
                    context.downstream_tokens = {}
                context.downstream_tokens[resource] = downstream_token
                
            except Exception as e:
                print(f"Failed to get downstream token: {str(e)}")
                # Continue without downstream token - method can handle the absence
                
            return func(self, event, context, *args, **kwargs)
        return wrapper
    return decorator


class MCPServerWithOBO:
    """
    MCP server with On-Behalf-Of (OBO) flow support for accessing downstream APIs
    """
    
    def __init__(self):
        self.server_name = "mcp-server-with-obo"
        self.server_version = "1.0.0"
        self.initialized = False
        self.client_info = {}
        self.obo_manager = OBOTokenManager(
            client_id=os.environ.get('CLIENT_ID'),
            client_secret=os.environ.get('CLIENT_SECRET')
        )
    
    def handle_initialize(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """Handle the initialize method"""
        protocol_version = params.get('protocolVersion', '')
        capabilities = params.get('capabilities', {})
        client_info = params.get('clientInfo', {})
        
        # Store client info
        self.client_info = client_info
        self.initialized = True
        
        # Return server capabilities with OBO support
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
                },
                "extensions": {
                    "obo": {
                        "enabled": True,
                        "downstream_resources": [
                            "https://graph.microsoft.com",
                            "https://management.azure.com"
                        ]
                    }
                }
            }
        )
    
    def handle_tools_list(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """List available tools including those that use OBO"""
        tools = [
            MCPProtocol.create_tool(
                "get_user_profile",
                "Get user profile from Microsoft Graph using OBO",
                {
                    "type": "object",
                    "properties": {
                        "include_photo": {
                            "type": "boolean",
                            "description": "Include user photo",
                            "default": False
                        }
                    }
                }
            ),
            MCPProtocol.create_tool(
                "list_user_files",
                "List user's files from OneDrive using OBO",
                {
                    "type": "object",
                    "properties": {
                        "folder": {
                            "type": "string",
                            "description": "Folder path to list",
                            "default": "/"
                        },
                        "limit": {
                            "type": "integer",
                            "description": "Maximum number of files to return",
                            "default": 10
                        }
                    }
                }
            ),
            MCPProtocol.create_tool(
                "get_user_calendar",
                "Get user's calendar events using OBO",
                {
                    "type": "object",
                    "properties": {
                        "days": {
                            "type": "integer",
                            "description": "Number of days to fetch",
                            "default": 7
                        }
                    }
                }
            ),
            MCPProtocol.create_tool(
                "list_azure_resources",
                "List Azure resources accessible to user using OBO",
                {
                    "type": "object",
                    "properties": {
                        "subscription_id": {
                            "type": "string",
                            "description": "Azure subscription ID"
                        },
                        "resource_type": {
                            "type": "string",
                            "description": "Type of resources to list",
                            "enum": ["all", "vm", "storage", "database"]
                        }
                    }
                }
            )
        ]
        
        return MCPProtocol.create_tools_list_response(tools)
    
    @requires_downstream_access(
        resource='https://graph.microsoft.com',
        scopes='User.Read'
    )
    def handle_get_user_profile(self, event: Dict, context: Any, arguments: Dict) -> Dict:
        """Get user profile from Microsoft Graph using OBO token"""
        
        graph_token = context.downstream_tokens.get('https://graph.microsoft.com')
        if not graph_token:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content("Failed to obtain Graph API access token")],
                is_error=True
            )
        
        try:
            # Call Microsoft Graph API
            response = requests.get(
                'https://graph.microsoft.com/v1.0/me',
                headers={'Authorization': f'Bearer {graph_token}'},
                timeout=30
            )
            
            if response.status_code != 200:
                return MCPProtocol.create_tool_call_response(
                    [MCPProtocol.create_text_content(f"Graph API error: {response.text}")],
                    is_error=True
                )
            
            user_data = response.json()
            
            # Format response
            profile_text = f"""User Profile (via OBO):
Name: {user_data.get('displayName', 'N/A')}
Email: {user_data.get('mail', user_data.get('userPrincipalName', 'N/A'))}
Job Title: {user_data.get('jobTitle', 'N/A')}
Department: {user_data.get('department', 'N/A')}
Office: {user_data.get('officeLocation', 'N/A')}
Mobile: {user_data.get('mobilePhone', 'N/A')}"""
            
            # Get photo if requested
            if arguments.get('include_photo'):
                photo_response = requests.get(
                    'https://graph.microsoft.com/v1.0/me/photo/$value',
                    headers={'Authorization': f'Bearer {graph_token}'},
                    timeout=30
                )
                
                if photo_response.status_code == 200:
                    # Convert photo to base64
                    photo_base64 = base64.b64encode(photo_response.content).decode('utf-8')
                    return MCPProtocol.create_tool_call_response([
                        MCPProtocol.create_text_content(profile_text),
                        MCPProtocol.create_image_content(photo_base64, 'image/jpeg')
                    ])
            
            return MCPProtocol.create_tool_call_response([
                MCPProtocol.create_text_content(profile_text)
            ])
            
        except Exception as e:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content(f"Error fetching user profile: {str(e)}")],
                is_error=True
            )
    
    @requires_downstream_access(
        resource='https://graph.microsoft.com',
        scopes='Files.Read'
    )
    def handle_list_user_files(self, event: Dict, context: Any, arguments: Dict) -> Dict:
        """List user's files from OneDrive using OBO token"""
        
        graph_token = context.downstream_tokens.get('https://graph.microsoft.com')
        if not graph_token:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content("Failed to obtain Graph API access token")],
                is_error=True
            )
        
        try:
            folder = arguments.get('folder', '/')
            limit = min(arguments.get('limit', 10), 50)  # Cap at 50
            
            # Build Graph API URL
            if folder == '/':
                url = f'https://graph.microsoft.com/v1.0/me/drive/root/children?$top={limit}'
            else:
                url = f'https://graph.microsoft.com/v1.0/me/drive/root:/{folder}:/children?$top={limit}'
            
            response = requests.get(
                url,
                headers={'Authorization': f'Bearer {graph_token}'},
                timeout=30
            )
            
            if response.status_code != 200:
                return MCPProtocol.create_tool_call_response(
                    [MCPProtocol.create_text_content(f"Graph API error: {response.text}")],
                    is_error=True
                )
            
            files_data = response.json()
            files = files_data.get('value', [])
            
            # Format file list
            file_list = f"Files in {folder} (via OBO):\n\n"
            for file in files:
                file_type = "📁" if file.get('folder') else "📄"
                size = file.get('size', 0)
                size_str = f"{size:,} bytes" if size < 1024*1024 else f"{size/1024/1024:.2f} MB"
                modified = file.get('lastModifiedDateTime', 'Unknown')[:10]
                
                file_list += f"{file_type} {file['name']}\n"
                file_list += f"   Size: {size_str}, Modified: {modified}\n"
                
                if file.get('webUrl'):
                    file_list += f"   URL: {file['webUrl']}\n"
                file_list += "\n"
            
            return MCPProtocol.create_tool_call_response([
                MCPProtocol.create_text_content(file_list)
            ])
            
        except Exception as e:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content(f"Error listing files: {str(e)}")],
                is_error=True
            )
    
    @requires_downstream_access(
        resource='https://graph.microsoft.com',
        scopes='Calendars.Read'
    )
    def handle_get_user_calendar(self, event: Dict, context: Any, arguments: Dict) -> Dict:
        """Get user's calendar events using OBO token"""
        
        graph_token = context.downstream_tokens.get('https://graph.microsoft.com')
        if not graph_token:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content("Failed to obtain Graph API access token")],
                is_error=True
            )
        
        try:
            days = arguments.get('days', 7)
            start_date = datetime.utcnow().isoformat() + 'Z'
            end_date = (datetime.utcnow() + timedelta(days=days)).isoformat() + 'Z'
            
            # Get calendar events
            response = requests.get(
                f'https://graph.microsoft.com/v1.0/me/calendarView?startDateTime={start_date}&endDateTime={end_date}',
                headers={'Authorization': f'Bearer {graph_token}'},
                timeout=30
            )
            
            if response.status_code != 200:
                return MCPProtocol.create_tool_call_response(
                    [MCPProtocol.create_text_content(f"Graph API error: {response.text}")],
                    is_error=True
                )
            
            events_data = response.json()
            events = events_data.get('value', [])
            
            # Format calendar
            calendar_text = f"Calendar for next {days} days (via OBO):\n\n"
            
            if not events:
                calendar_text += "No events scheduled.\n"
            else:
                for event in events:
                    subject = event.get('subject', 'No subject')
                    start = event.get('start', {}).get('dateTime', '')[:16].replace('T', ' ')
                    end = event.get('end', {}).get('dateTime', '')[:16].replace('T', ' ')
                    location = event.get('location', {}).get('displayName', 'No location')
                    
                    calendar_text += f"📅 {subject}\n"
                    calendar_text += f"   Time: {start} - {end}\n"
                    calendar_text += f"   Location: {location}\n"
                    
                    if event.get('isOnlineMeeting'):
                        calendar_text += "   🖥️ Online Meeting\n"
                    
                    calendar_text += "\n"
            
            return MCPProtocol.create_tool_call_response([
                MCPProtocol.create_text_content(calendar_text)
            ])
            
        except Exception as e:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content(f"Error fetching calendar: {str(e)}")],
                is_error=True
            )
    
    @requires_downstream_access(
        resource='https://management.azure.com',
        scopes='https://management.azure.com/user_impersonation'
    )
    def handle_list_azure_resources(self, event: Dict, context: Any, arguments: Dict) -> Dict:
        """List Azure resources using OBO token"""
        
        azure_token = context.downstream_tokens.get('https://management.azure.com')
        if not azure_token:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content("Failed to obtain Azure Management API access token")],
                is_error=True
            )
        
        try:
            subscription_id = arguments.get('subscription_id')
            resource_type = arguments.get('resource_type', 'all')
            
            if not subscription_id:
                # Get subscriptions first
                response = requests.get(
                    'https://management.azure.com/subscriptions?api-version=2020-01-01',
                    headers={'Authorization': f'Bearer {azure_token}'},
                    timeout=30
                )
                
                if response.status_code != 200:
                    return MCPProtocol.create_tool_call_response(
                        [MCPProtocol.create_text_content(f"Azure API error: {response.text}")],
                        is_error=True
                    )
                
                subs = response.json().get('value', [])
                if not subs:
                    return MCPProtocol.create_tool_call_response(
                        [MCPProtocol.create_text_content("No Azure subscriptions found")],
                        is_error=True
                    )
                
                subscription_id = subs[0]['subscriptionId']
            
            # Get resources
            url = f'https://management.azure.com/subscriptions/{subscription_id}/resources?api-version=2021-04-01'
            
            if resource_type != 'all':
                type_map = {
                    'vm': 'Microsoft.Compute/virtualMachines',
                    'storage': 'Microsoft.Storage/storageAccounts',
                    'database': 'Microsoft.Sql/servers'
                }
                if resource_type in type_map:
                    url += f'&$filter=resourceType eq \'{type_map[resource_type]}\''
            
            response = requests.get(
                url,
                headers={'Authorization': f'Bearer {azure_token}'},
                timeout=30
            )
            
            if response.status_code != 200:
                return MCPProtocol.create_tool_call_response(
                    [MCPProtocol.create_text_content(f"Azure API error: {response.text}")],
                    is_error=True
                )
            
            resources = response.json().get('value', [])
            
            # Format resource list
            resource_text = f"Azure Resources (via OBO):\n"
            resource_text += f"Subscription: {subscription_id}\n\n"
            
            if not resources:
                resource_text += "No resources found.\n"
            else:
                for resource in resources[:20]:  # Limit to 20
                    name = resource.get('name', 'Unknown')
                    res_type = resource.get('type', 'Unknown').split('/')[-1]
                    location = resource.get('location', 'Unknown')
                    rg = resource.get('id', '').split('/')[4] if '/' in resource.get('id', '') else 'Unknown'
                    
                    resource_text += f"🔷 {name}\n"
                    resource_text += f"   Type: {res_type}\n"
                    resource_text += f"   Location: {location}\n"
                    resource_text += f"   Resource Group: {rg}\n\n"
            
            return MCPProtocol.create_tool_call_response([
                MCPProtocol.create_text_content(resource_text)
            ])
            
        except Exception as e:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content(f"Error listing Azure resources: {str(e)}")],
                is_error=True
            )
    
    def handle_tool_call(self, event: Dict, context: Any, params: Dict[str, Any]) -> Dict[str, Any]:
        """Execute a tool with OBO support"""
        tool_name = params.get('name', '')
        arguments = params.get('arguments', {})
        
        # Map tool names to handlers
        tool_handlers = {
            'get_user_profile': self.handle_get_user_profile,
            'list_user_files': self.handle_list_user_files,
            'get_user_calendar': self.handle_get_user_calendar,
            'list_azure_resources': self.handle_list_azure_resources
        }
        
        if tool_name in tool_handlers:
            return tool_handlers[tool_name](event, context, arguments)
        else:
            return MCPProtocol.create_tool_call_response(
                [MCPProtocol.create_text_content(f"Unknown tool: {tool_name}")],
                is_error=True
            )
    
    def handle_resources_list(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """List available resources that can be accessed via OBO"""
        resources = [
            MCPProtocol.create_resource(
                "graph://me",
                "Current User Profile",
                "User profile from Microsoft Graph",
                "application/json"
            ),
            MCPProtocol.create_resource(
                "graph://me/drive",
                "User's OneDrive",
                "Files and folders in OneDrive",
                "application/json"
            ),
            MCPProtocol.create_resource(
                "graph://me/calendar",
                "User's Calendar",
                "Calendar events and meetings",
                "application/json"
            ),
            MCPProtocol.create_resource(
                "azure://subscriptions",
                "Azure Subscriptions",
                "Azure subscriptions accessible to user",
                "application/json"
            )
        ]
        
        return MCPProtocol.create_resources_list_response(resources)


def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    Lambda handler for MCP server with OBO support
    """
    
    try:
        # Validate authorization token
        headers = event.get('headers', {})
        is_valid, claims = auth_utils.validate_bearer_token(headers)
        
        if not is_valid:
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
        
        # Parse MCP request
        body = event.get('body', '{}')
        if event.get('isBase64Encoded'):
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
        
        # Create server instance
        server = MCPServerWithOBO()
        
        # Handle MCP methods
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
                result = server.handle_tool_call(event, context, params)
        
        elif method == MCPMethod.LIST_RESOURCES.value:
            if not server.initialized:
                error = MCPProtocol.create_error(-32002, "Server not initialized")
            else:
                result = server.handle_resources_list(params)
        
        else:
            error = MCPProtocol.create_error(-32601, f"Method not found: {method}")
        
        # Create and return response
        response = MCPProtocol.create_response(request_id, result, error)
        
        return {
            'statusCode': 200,
            'body': json.dumps(response),
            'headers': {
                'Content-Type': 'application/json',
                'X-MCP-Version': MCPProtocol.VERSION,
                'X-OBO-Enabled': 'true',
                'X-Client-ID': claims.get('client_id', ''),
                'X-Session-ID': claims.get('session_id', '')
            }
        }
        
    except Exception as e:
        print(f"Error in MCP server with OBO: {str(e)}")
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
import os
import jwt
import logging
from functools import wraps
from flask import request, jsonify, g
from app.models.People_Models.user import User
from app.utils.observability import set_member

logger = logging.getLogger(__name__)

def jwt_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        token = None
        auth_header = request.headers.get('Authorization')
        if auth_header and auth_header.startswith('Bearer '):
            token = auth_header.split(' ')[1]
        if not token:
            return jsonify({'error': 'Authorization token required'}), 401
        try:
            jwt_secret = os.environ.get('JWT_SECRET', '')
            payload = jwt.decode(token, jwt_secret, algorithms=['HS256'])
            user_id = payload.get('user_id')
            user = User.query.get(user_id)
            if not user:
                return jsonify({'error': 'User not found'}), 404
            g.current_user = user
            set_member(user.id)  # error tracking: tag errors with the member id only (no-op if off)
        except (jwt.ExpiredSignatureError, jwt.InvalidTokenError):
            return jsonify({'error': 'Invalid or expired token'}), 401
        except Exception:
            logger.exception("Unexpected error in jwt_required")
            return jsonify({'error': 'Authentication error'}), 500
        return f(*args, **kwargs)
    return decorated_function

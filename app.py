
import os
from uuid import UUID

from flask import Flask, jsonify, request
from flask_cors import CORS
from supabase import create_client, Client
from postgrest import APIError
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

CORS(app, resources={r"/api/*": {"origins": "*"}})

SUPABASE_URL = os.environ.get("SUPABASE_URL")
SUPABASE_PUBLISHABLE_KEY = os.environ.get("SUPABASE_PUBLISHABLE_KEY")

if not SUPABASE_URL or not SUPABASE_PUBLISHABLE_KEY:
    raise ValueError("Supabase environment variables are missing.")

supabase: Client = create_client(
    SUPABASE_URL,
    SUPABASE_PUBLISHABLE_KEY
)

def valid_uuid(value):
    try:
        return str(UUID(str(value)))
    except (ValueError, TypeError, AttributeError):
        return None

def error_response(message, status_code):
    return jsonify({"error": message}), status_code

@app.route("/")
def index():
    return jsonify({
        "message": "Event Management API is running",
        "endpoints": [
            "GET /api/events",
            "GET /api/events/<id>",
            "POST /api/registrations",
            "GET /api/me/registrations?user_id=<uuid>",
            "GET /api/events/<id>/registrations"
        ]
    })

# 1. GET /api/events
# Browse all events

@app.route("/api/events", methods=["GET"])
def get_events():
    try:
        response = supabase.table("events").select("*").execute()

        return jsonify({
            "success": True,
            "count": len(response.data),
            "events": response.data
        }), 200

    except APIError as error:
        return error_response(str(error.message), 500)

# 2. GET /api/events/<id>
# Get individual event details

@app.route("/api/events/<event_id>", methods=["GET"])
def get_event(event_id):
    event_id = valid_uuid(event_id)

    if not event_id:
        return error_response("Invalid event ID", 400)

    try:
        response = (
            supabase.table("events")
            .select("*")
            .eq("id", event_id)
            .execute()
        )

        if not response.data:
            return error_response("Event not found", 404)

        return jsonify({
            "success": True,
            "event": response.data[0]
        }), 200

    except APIError as error:
        return error_response(str(error.message), 500)

# 3. POST /api/registrations
# Create event registration

@app.route("/api/registrations", methods=["POST"])
def create_registration():
    data = request.get_json(silent=True) or {}

    user_id = valid_uuid(data.get("user_id"))
    event_id = valid_uuid(data.get("event_id"))

    if not user_id or not event_id:
        return error_response(
            "Valid user_id and event_id are required",
            400
        )

    try:
        # Check whether user exists
        user = (
            supabase.table("users")
            .select("id")
            .eq("id", user_id)
            .execute()
        )

        if not user.data:
            return error_response("User not found", 404)

        # Check whether event exists
        event = (
            supabase.table("events")
            .select("*")
            .eq("id", event_id)
            .execute()
        )

        if not event.data:
            return error_response("Event not found", 404)

        event_data = event.data[0]

        # Check for duplicate registration
        existing = (
            supabase.table("registrations")
            .select("id")
            .eq("user_id", user_id)
            .eq("event_id", event_id)
            .execute()
        )

        if existing.data:
            return error_response(
                "User is already registered for this event",
                409
            )

        # Check event capacity
        registrations = (
            supabase.table("registrations")
            .select("id")
            .eq("event_id", event_id)
            .execute()
        )

        capacity = event_data.get("capacity")

        if capacity is not None and len(registrations.data) >= capacity:
            return error_response(
                "Event registration is full",
                409
            )

        # Create registration
        response = (
            supabase.table("registrations")
            .insert({
                "user_id": user_id,
                "event_id": event_id
            })
            .execute()
        )

        return jsonify({
            "success": True,
            "message": "Registration successful",
            "registration": response.data[0]
        }), 201

    except APIError as error:
        return error_response(str(error.message), 500)

# 4. GET /api/me/registrations
# Get registrations for a specific user

@app.route("/api/me/registrations", methods=["GET"])
def get_my_registrations():
    user_id = valid_uuid(request.args.get("user_id"))

    if not user_id:
        return error_response(
            "Valid user_id query parameter is required",
            400
        )

    try:
        response = (
            supabase.table("registrations")
            .select("*")
            .eq("user_id", user_id)
            .execute()
        )

        return jsonify({
            "success": True,
            "count": len(response.data),
            "registrations": response.data
        }), 200

    except APIError as error:
        return error_response(str(error.message), 500)

# 5. GET /api/events/<id>/registrations
# Get attendee list for an event

@app.route("/api/events/<event_id>/registrations", methods=["GET"])
def get_event_registrations(event_id):
    event_id = valid_uuid(event_id)

    if not event_id:
        return error_response("Invalid event ID", 400)

    try:
        # Check event
        event = (
            supabase.table("events")
            .select("*")
            .eq("id", event_id)
            .execute()
        )

        if not event.data:
            return error_response("Event not found", 404)

        # Fetch registrations
        registrations = (
            supabase.table("registrations")
            .select("*")
            .eq("event_id", event_id)
            .execute()
        )

        if not registrations.data:
            return jsonify({
                "success": True,
                "count": 0,
                "attendees": []
            }), 200

        # Get registered user IDs
        user_ids = list({
            registration["user_id"]
            for registration in registrations.data
        })

        # Fetch user details
        users = (
            supabase.table("users")
            .select("id, email, role")
            .in_("id", user_ids)
            .execute()
        )

        return jsonify({
            "success": True,
            "event": event.data[0],
            "count": len(users.data),
            "attendees": users.data
        }), 200

    except APIError as error:
        return error_response(str(error.message), 500)

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    )

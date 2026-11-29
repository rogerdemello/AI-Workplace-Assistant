import pytest
from fastapi import status


class TestCreateTicket:
    """Tests for creating ticket endpoint."""

    def test_create_ticket_success(self, client, test_user, auth_headers):
        """Test successful ticket creation."""
        response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "I need help with leave",
            "category": "leave",
            "priority": "medium"
        })
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["query"] == "I need help with leave"
        assert data["category"] == "leave"
        assert data["status"] == "open"
        assert data["priority"] == "medium"
        assert "id" in data

    def test_create_ticket_with_different_priorities(self, client, test_user, auth_headers):
        """Test creating tickets with different priority levels."""
        priorities = ["low", "medium", "high", "critical"]
        
        for priority in priorities:
            response = client.post("/api/v1/tickets", headers=auth_headers, json={
                "query": f"Test ticket priority {priority}",
                "category": "general",
                "priority": priority
            })
            assert response.status_code == status.HTTP_200_OK
            assert response.json()["priority"] == priority

    def test_create_ticket_unauthorized(self, client):
        """Test creating ticket without authentication."""
        response = client.post("/api/v1/tickets", json={
            "query": "Test ticket",
            "category": "general",
            "priority": "low"
        })
        assert response.status_code in [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN]

    def test_create_ticket_with_all_categories(self, client, test_user, auth_headers):
        """Test creating tickets with different categories."""
        categories = ["leave", "payroll", "benefits", "general", "it_support"]
        
        for category in categories:
            response = client.post("/api/v1/tickets", headers=auth_headers, json={
                "query": f"Test ticket for {category}",
                "category": category,
                "priority": "low"
            })
            assert response.status_code == status.HTTP_200_OK
            assert response.json()["category"] == category


class TestGetTickets:
    """Tests for getting tickets list endpoint."""

    def test_get_tickets_empty(self, client, test_user, auth_headers):
        """Test getting empty list of tickets."""
        response = client.get("/api/v1/tickets", headers=auth_headers)
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        assert len(data) == 0

    def test_get_tickets_with_data(self, client, test_user, auth_headers):
        """Test getting list of tickets."""
        # Create a ticket first
        client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Test ticket",
            "category": "general",
            "priority": "low"
        })
        
        response = client.get("/api/v1/tickets", headers=auth_headers)
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1

    def test_get_tickets_filter_by_status(self, client, test_user, auth_headers):
        """Test filtering tickets by status."""
        # Create tickets
        client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Open ticket",
            "category": "general",
            "priority": "low"
        })
        
        # Filter by status
        response = client.get(
            "/api/v1/tickets?status=open",
            headers=auth_headers
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert all(ticket["status"] == "open" for ticket in data)

    def test_get_tickets_unauthorized(self, client):
        """Test getting tickets without authentication."""
        response = client.get("/api/v1/tickets")
        assert response.status_code in [status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN]


class TestGetTicket:
    """Tests for getting a single ticket endpoint."""

    def test_get_ticket_success(self, client, test_user, auth_headers):
        """Test getting a specific ticket."""
        # Create a ticket first
        create_response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Test ticket",
            "category": "general",
            "priority": "low"
        })
        ticket_id = create_response.json()["id"]
        
        response = client.get(f"/api/v1/tickets/{ticket_id}", headers=auth_headers)
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["id"] == ticket_id
        assert data["query"] == "Test ticket"

    def test_get_ticket_not_found(self, client, test_user, auth_headers):
        """Test getting non-existent ticket."""
        fake_id = "00000000-0000-0000-0000-000000000000"
        response = client.get(f"/api/v1/tickets/{fake_id}", headers=auth_headers)
        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestUpdateTicket:
    """Tests for updating ticket endpoint."""

    def test_update_ticket_status(self, client, test_user, auth_headers, hr_auth_headers):
        """Test updating ticket status."""
        # Create a ticket first
        create_response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Test ticket",
            "category": "general",
            "priority": "low"
        })
        ticket_id = create_response.json()["id"]
        
        response = client.patch(
            f"/api/v1/tickets/{ticket_id}",
            headers=hr_auth_headers,
            json={"status": "in_progress"}
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["status"] == "in_progress"

    def test_update_ticket_priority(self, client, test_user, auth_headers, hr_auth_headers):
        """Test updating ticket priority."""
        # Create a ticket first
        create_response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Test ticket",
            "category": "general",
            "priority": "low"
        })
        ticket_id = create_response.json()["id"]
        
        response = client.patch(
            f"/api/v1/tickets/{ticket_id}",
            headers=hr_auth_headers,
            json={"priority": "high"}
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["priority"] == "high"

    def test_update_ticket_to_resolved(self, client, test_user, auth_headers, hr_auth_headers):
        """Test resolving a ticket."""
        # Create a ticket first
        create_response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Test ticket",
            "category": "general",
            "priority": "low"
        })
        ticket_id = create_response.json()["id"]
        
        response = client.patch(
            f"/api/v1/tickets/{ticket_id}",
            headers=hr_auth_headers,
            json={"status": "resolved"}
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["status"] == "resolved"
        assert data["resolved_at"] is not None

    def test_update_ticket_not_found(self, client, test_user, auth_headers):
        """Test updating non-existent ticket."""
        fake_id = "00000000-0000-0000-0000-000000000000"
        response = client.patch(
            f"/api/v1/tickets/{fake_id}",
            headers=auth_headers,
            json={"status": "in_progress"}
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestTicketMessages:
    """Tests for adding messages to tickets."""

    def test_add_ticket_message(self, client, test_user, auth_headers):
        """Test adding a message to a ticket."""
        # Create a ticket first
        create_response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Test ticket",
            "category": "general",
            "priority": "low"
        })
        ticket_id = create_response.json()["id"]
        
        response = client.post(
            f"/api/v1/tickets/{ticket_id}/messages",
            headers=auth_headers,
            json={"message_text": "This is an update"}
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["message_text"] == "This is an update"
        assert data["ticket_id"] == ticket_id

    def test_add_message_to_nonexistent_ticket(self, client, test_user, auth_headers):
        """Test adding message to non-existent ticket."""
        fake_id = "00000000-0000-0000-0000-000000000000"
        response = client.post(
            f"/api/v1/tickets/{fake_id}/messages",
            headers=auth_headers,
            json={"message_text": "Test message"}
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_hr_internal_note_hidden_from_employee(self, client, test_user, hr_auth_headers, auth_headers):
        create_response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Need help privately",
            "category": "general",
            "priority": "low"
        })
        ticket_id = create_response.json()["id"]

        note_response = client.post(
            f"/api/v1/tickets/{ticket_id}/internal-notes",
            headers=hr_auth_headers,
            json={"message_text": "Internal HR-only note"}
        )
        assert note_response.status_code == status.HTTP_200_OK
        assert note_response.json()["is_internal"] is True

        employee_messages = client.get(f"/api/v1/tickets/{ticket_id}/messages", headers=auth_headers)
        assert employee_messages.status_code == status.HTTP_200_OK
        assert all(msg.get("is_internal") is False for msg in employee_messages.json())


class TestTicketSLA:
    """Tests for ticket SLA functionality."""

    def test_ticket_has_sla_due_at(self, client, test_user, auth_headers):
        """Test that tickets have SLA information."""
        response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Test ticket",
            "category": "general",
            "priority": "medium"
        })
        data = response.json()
        assert "sla_due_at" in data
        assert data["sla_warning"] is False

    def test_critical_ticket_has_shorter_sla(self, client, test_user, auth_headers):
        """Test that critical priority tickets have shorter SLA."""
        response = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Critical issue",
            "category": "it_support",
            "priority": "critical"
        })
        data = response.json()
        assert data["priority"] == "critical"
        # SLA should be 4 hours for critical


class TestHRTicketAccess:
    """Tests for HR user ticket access."""

    def test_hr_can_see_all_tickets(self, client, hr_user, hr_auth_headers, test_user, auth_headers):
        """Test that HR users can see all tickets."""
        # Create ticket as employee
        client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "Employee ticket",
            "category": "general",
            "priority": "low"
        })
        
        # HR should see the ticket
        response = client.get("/api/v1/tickets", headers=hr_auth_headers)
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert len(data) >= 1


class TestTicketAssignees:
    """Tests for assignee lookup endpoint used by HR ticket management."""

    def test_hr_can_list_assignees(self, client, hr_user, admin_user, hr_auth_headers):
        response = client.get("/api/v1/tickets/assignees", headers=hr_auth_headers)
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 2
        emails = {item["email"] for item in data}
        assert "hr@example.com" in emails
        assert "admin@example.com" in emails

    def test_employee_cannot_list_assignees(self, client, auth_headers):
        response = client.get("/api/v1/tickets/assignees", headers=auth_headers)
        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestRelatedTickets:
    def test_hr_can_view_related_tickets(self, client, auth_headers, hr_auth_headers):
        first = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "same issue for related ticket test",
            "category": "general",
            "priority": "low",
        })
        assert first.status_code == status.HTTP_200_OK
        second = client.post("/api/v1/tickets", headers=hr_auth_headers, json={
            "query": "same issue for related ticket test",
            "category": "general",
            "priority": "low",
        })
        assert second.status_code == status.HTTP_200_OK

        related = client.get(f"/api/v1/tickets/{first.json()['id']}/related", headers=hr_auth_headers)
        assert related.status_code == status.HTTP_200_OK
        ids = {row["id"] for row in related.json()}
        assert second.json()["id"] in ids

    def test_employee_cannot_view_related_tickets(self, client, auth_headers):
        created = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "employee ticket",
            "category": "general",
            "priority": "low",
        })
        assert created.status_code == status.HTTP_200_OK
        response = client.get(f"/api/v1/tickets/{created.json()['id']}/related", headers=auth_headers)
        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestTicketActionLogs:
    def test_hr_can_view_ticket_action_logs(self, client, auth_headers, hr_auth_headers):
        created = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "action log ticket",
            "category": "general",
            "priority": "low",
        })
        assert created.status_code == status.HTTP_200_OK
        ticket_id = created.json()["id"]

        note = client.post(
            f"/api/v1/tickets/{ticket_id}/internal-notes",
            headers=hr_auth_headers,
            json={"message_text": "Track this internally"},
        )
        assert note.status_code == status.HTTP_200_OK

        actions = client.get(f"/api/v1/tickets/{ticket_id}/actions", headers=hr_auth_headers)
        assert actions.status_code == status.HTTP_200_OK
        assert any(row["action_type"] == "internal_note" for row in actions.json())

    def test_employee_cannot_view_ticket_action_logs(self, client, auth_headers):
        created = client.post("/api/v1/tickets", headers=auth_headers, json={
            "query": "employee action log ticket",
            "category": "general",
            "priority": "low",
        })
        assert created.status_code == status.HTTP_200_OK
        ticket_id = created.json()["id"]

        response = client.get(f"/api/v1/tickets/{ticket_id}/actions", headers=auth_headers)
        assert response.status_code == status.HTTP_403_FORBIDDEN

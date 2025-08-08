from django.shortcuts import render, redirect
from django.core.mail import send_mail
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.db import transaction
from .models import OTPVerification, LeaveApplication, EmployeeProfile
from .forms import SignupForm
from datetime import date, datetime,timedelta
import random
import logging
from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.db.models import Sum
from .models import Notice





logger = logging.getLogger(__name__)

def homepage(request):
    return render(request, 'accounts/home.html')

def generate_otp():
    return str(random.randint(100000, 999999))

def signup_view(request):
    if request.method == 'POST':
        form = SignupForm(request.POST)
        face_image_data = request.POST.get('face_image')  # Base64 face image (optional)

        if form.is_valid():
            email = form.cleaned_data['email']

            # Clean old OTPs
            OTPVerification.objects.filter(email=email).delete()

            # Save temporary user data in session
            request.session['temp_user'] = {
                'email': email,
                'username': form.cleaned_data['username'],
                'password': form.cleaned_data['password']
            }

            otp = generate_otp()
            OTPVerification.objects.create(email=email, otp_code=otp)

            # Store face image (optional) in session for later registration
            if face_image_data:
                request.session['face_image'] = face_image_data

            try:
                send_mail(
                    'Your OTP Code - Account Verification',
                    f'Your OTP verification code is: {otp}\n\nThis code will expire in 5 minutes.',
                    settings.EMAIL_HOST_USER,
                    [email],
                    fail_silently=False,
                )
                messages.success(request, f'OTP sent to {email}!')
                return redirect('accounts:otp_verify')
            except Exception as e:
                logger.error(f'Failed to send OTP: {str(e)}')
                messages.error(request, 'Failed to send OTP. Please try again.')
                return redirect('accounts:signup')
    else:
        form = SignupForm()

    return render(request, 'accounts/signup.html', {'form': form})

import base64
import numpy as np
from PIL import Image
import face_recognition
from io import BytesIO

def login_view(request):
    if request.method == 'POST':
        username = request.POST.get('username')
        password = request.POST.get('password')
        face_image_data = request.POST.get('face_image')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            if face_image_data:
                try:
                    # Decode base64 image
                    face_image_data = face_image_data.split(',')[1]  # remove data:image/jpeg;base64,
                    image_bytes = base64.b64decode(face_image_data)
                    image = Image.open(BytesIO(image_bytes)).convert('RGB')
                    image_np = np.array(image)

                    # Get face encoding from image
                    face_encodings = face_recognition.face_encodings(image_np)

                    if len(face_encodings) == 0:
                        messages.error(request, 'No face detected. Please try again.')
                        return redirect('accounts:login')

                    input_encoding = face_encodings[0]

                    # Get stored encoding from profile
                    profile = EmployeeProfile.objects.get(user=user)
                    if not profile.face_encoding:
                        messages.warning(request, "No face encoding registered for this account.")
                        return redirect('accounts:login')

                    stored_encoding = np.frombuffer(profile.face_encoding, dtype=np.float64)  # ✅


                    # Compare faces
                    match = face_recognition.compare_faces([stored_encoding], input_encoding)[0]

                    if not match:
                        messages.error(request, 'Face does not match. Access denied.')
                        return redirect('accounts:login')

                except Exception as e:
                    print("Face recognition error:", e)
                    messages.error(request, "Error during face verification.")
                    return redirect('accounts:login')

            # If match or no face provided (optional)
            login(request, user)
            messages.success(request, f'Welcome back, {user.username}!')
            return redirect('accounts:dashboard')

        else:
            messages.error(request, 'Invalid username or password.')

    return render(request, 'accounts/login.html')


import base64
import numpy as np
from PIL import Image
import face_recognition
from io import BytesIO

def otp_verify_view(request):
    if request.method == 'POST':
        entered_otp = request.POST.get('otp', '').strip()
        temp_user = request.session.get('temp_user')
        face_image_data = request.session.get('face_image')  # <-- get it from session if stored

        if not temp_user:
            messages.error(request, 'Session expired. Please sign up again.')
            return redirect('accounts:signup')

        email = temp_user['email']

        try:
            otp_obj = OTPVerification.objects.filter(email=email, is_used=False).latest('created_at')

            if otp_obj.is_expired():
                messages.error(request, 'OTP has expired. Please request a new one.')
                return redirect('accounts:signup')

            if otp_obj.otp_code == entered_otp:
                with transaction.atomic():
                    # Mark OTP as used
                    otp_obj.is_used = True
                    otp_obj.save()

                    # Create user
                    user = User.objects.create_user(
                        username=temp_user['username'],
                        email=temp_user['email'],
                        password=temp_user['password']
                    )

                    # Process face encoding (if available)
                    face_encoding_bytes = None

                    if face_image_data:
                        try:
                            face_image_data = face_image_data.split(',')[1]  # remove "data:image/jpeg;base64,"
                            image_bytes = base64.b64decode(face_image_data)
                            image = Image.open(BytesIO(image_bytes)).convert('RGB')
                            image_np = np.array(image)

                            encodings = face_recognition.face_encodings(image_np)
                            if encodings:
                                face_encoding = encodings[0]
                                face_encoding_bytes = face_encoding.tobytes()  # ✅ CORRECT FORMAT
                            else:
                                messages.warning(request, "No face detected during signup.")
                        except Exception as e:
                            print("Face encoding error:", e)
                            messages.warning(request, "Error in face encoding. Continuing without face data.")

                    # Save employee profile
                    EmployeeProfile.objects.create(user=user, face_encoding=face_encoding_bytes)

                    # Clean session
                    request.session.pop('temp_user', None)
                    request.session.pop('face_image', None)
                    OTPVerification.objects.filter(email=email).delete()

                    login(request, user)
                    messages.success(request, 'Account created successfully!')
                    return redirect('accounts:dashboard')

            else:
                messages.error(request, 'Invalid OTP code.')

        except OTPVerification.DoesNotExist:
            messages.error(request, 'OTP not found or already used.')
            return redirect('accounts:signup')

    return render(request, 'accounts/otp_verify.html')


@login_required
def dashboard_view(request):
    profile, created = EmployeeProfile.objects.get_or_create(user=request.user)

    # Get leave data
    leave_applications_all = LeaveApplication.objects.filter(user=request.user)
    leave_applications = leave_applications_all[:5]
    pending_leaves = leave_applications_all.filter(status='Pending').count()
    attendance_percentage = 88  # Replace with actual logic if needed

    # Get notices: general + personal
    notices = Notice.objects.filter(for_all=True) | Notice.objects.filter(recipient=request.user)
    notices = notices.order_by('-created_at')

    context = {
        'today': date.today(),
        'user': request.user,
        'profile': profile,
        'remaining_leaves': profile.remaining_leaves(),
        'used_leaves': profile.used_leaves,
        'total_leaves': profile.total_leaves,
        'pending_leaves': pending_leaves,
        'attendance_percentage': attendance_percentage,
        'recent_applications': leave_applications,
        'notices': notices,
    }

    return render(request, 'accounts/dashboard.html', context)

@login_required
def apply_leave(request):
    profile, created = EmployeeProfile.objects.get_or_create(user=request.user)
    
    if request.method == 'POST':
        leave_type = request.POST.get('leave_type')
        reason = request.POST.get('reason')
        days = int(request.POST.get('days', 0))
        start_date_str = request.POST.get('start_date')
        
        # Validate days
        if days <= 0:
            messages.error(request, "Number of days must be greater than 0.")
            return render(request, 'accounts/apply.html', {'profile': profile})
        
        # Check if user has enough leaves
        if not profile.can_apply_leave(days):
            messages.error(request, f"You don't have enough leave balance. You have {profile.remaining_leaves()} days remaining.")
            return render(request, 'accounts/apply.html', {'profile': profile})
        
        # Parse start date
        try:
            start_date = datetime.strptime(start_date_str, '%Y-%m-%d').date()
        except (ValueError, TypeError):
            messages.error(request, "Please provide a valid start date.")
            return render(request, 'accounts/apply.html', {'profile': profile})
        
        # Check if start date is not in the past
        if start_date < date.today():
            messages.error(request, "Start date cannot be in the past.")
            return render(request, 'accounts/apply.html', {'profile': profile})

        # Create leave application
        LeaveApplication.objects.create(
            user=request.user,
            leave_type=leave_type,
            reason=reason,
            days=days,
            start_date=start_date,
            status='Pending'
        )
        
        messages.success(request, "Leave application submitted successfully! It's pending approval.")
        return redirect('accounts:dashboard')

    return render(request, 'accounts/apply.html', {'profile': profile})

@login_required
def leave_history(request):
    applications = LeaveApplication.objects.filter(user=request.user).order_by('-submitted_at')
    profile, created = EmployeeProfile.objects.get_or_create(user=request.user)

    # Calculate only approved leaves
    approved_days = applications.filter(status='Approved').aggregate(total_days=Sum('days'))['total_days'] or 0

    total = profile.total_leaves
    remaining = max(total - approved_days, 0)

    # Overwrite for display only
    profile.used_leaves = approved_days
    profile.remaining_leaves_display = remaining  # temp field only for display

    context = {
        'applications': applications,
        'profile': profile,
    }
    return render(request, 'accounts/leave_history.html', context)


def logout_view(request):
    logout(request)
    messages.success(request, 'Logged out successfully!')
    return redirect('accounts:home')

@login_required
def delete_account_view(request):
    if request.method == 'POST':
        request.user.delete()
        messages.success(request, 'Your account has been deleted successfully.')
        return redirect('accounts:home')
    return render(request, 'accounts/delete_account_confirm.html')

@login_required
@require_GET
def leave_calendar_events(request):
    user = request.user
    user_leaves = user.leaveapplication_set.all()

    leave_events = [
        {
            "title": f"{leave.leave_type} Leave",
            "start": str(leave.start_date),
            "end": str(leave.end_date),
            "color": "#6366f1" if leave.status == 'Approved' else "#facc15" if leave.status == 'Pending' else "#f87171"
        }
        for leave in user_leaves
    ]

    festival_events = [
        {"title": "Republic Day", "start": "2025-01-26", "color": "#10b981"},
        {"title": "Holi", "start": "2025-03-14", "color": "#10b981"},
        {"title": "Ram Navami", "start": "2025-04-06", "color": "#10b981"},
        {"title": "Good Friday", "start": "2025-04-18", "color": "#10b981"},
        {"title": "Eid al-Fitr", "start": "2025-03-31", "color": "#10b981"},
        {"title": "Independence Day", "start": "2025-08-15", "color": "#10b981"},
        {"title": "Raksha Bandhan", "start": "2025-08-09", "color": "#10b981"},
        {"title": "Ganesh Chaturthi", "start": "2025-08-27", "color": "#10b981"},
        {"title": "Gandhi Jayanti", "start": "2025-10-02", "color": "#10b981"},
        {"title": "Dussehra", "start": "2025-10-02", "color": "#10b981"},
        {"title": "Diwali", "start": "2025-10-20", "color": "#10b981"},
        {"title": "Christmas", "start": "2025-12-25", "color": "#10b981"},
    ]

    return JsonResponse(leave_events + festival_events, safe=False)

@login_required
def notice_dashboard(request):
    notices = Notice.objects.filter(for_all=True) | Notice.objects.filter(recipient=request.user)
    notices = notices.order_by('-created_at')
    return render(request, 'accounts/notice_dashboard.html', {'notices': notices})
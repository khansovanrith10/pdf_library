"""Staff-only admin portal views for uploading, editing, and managing PDF books."""

from datetime import timedelta
from functools import wraps

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.forms import AuthenticationForm
from django.contrib.auth.views import redirect_to_login
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .forms import BookUploadForm, CategoryForm
from .models import Book, Category, DailyPageView


def staff_required(view_func):
    """Require an authenticated staff user; return 403 for authenticated non-staff."""

    @wraps(view_func)
    def _wrapped(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path(), login_url='portal:login')
        if not request.user.is_staff:
            return HttpResponseForbidden(
                render(request, 'portal/forbidden.html', status=403).content
            )
        return view_func(request, *args, **kwargs)

    return _wrapped


def _format_bytes(num_bytes):
    """Format byte count into a human-readable storage label."""
    size = float(num_bytes or 0)
    for unit in ('B', 'KB', 'MB', 'GB'):
        if size < 1024.0 or unit == 'GB':
            return f'{int(size)} {unit}' if unit == 'B' else f'{size:.1f} {unit}'
        size /= 1024.0
    return '0 B'


def portal_login(request):
    """Dedicated admin login page for the PDF upload portal."""
    if request.user.is_authenticated and request.user.is_staff:
        return redirect('portal:dashboard')

    next_url = request.POST.get('next') or request.GET.get('next') or ''
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            if not user.is_staff:
                form.add_error(
                    None,
                    _('This account does not have staff permission to access the admin upload portal.'),
                )
            else:
                login(request, user)
                if next_url and url_has_allowed_host_and_scheme(
                    next_url, allowed_hosts={request.get_host()}
                ):
                    return redirect(next_url)
                return redirect('portal:dashboard')
    else:
        form = AuthenticationForm(request)

    form.fields['username'].widget.attrs.update({
        'autocomplete': 'username',
        'autocorrect': 'off',
        'autocapitalize': 'none',
        'spellcheck': 'false',
    })
    form.fields['password'].widget.attrs.update({
        'autocomplete': 'current-password',
    })

    return render(
        request,
        'portal/login.html',
        {'form': form, 'next': next_url},
    )


@require_POST
def portal_logout(request):
    """Log out of the admin portal and return to the public library."""
    logout(request)
    messages.info(request, _('You have been signed out of the admin portal.'))
    return redirect('library:home')


@staff_required
def dashboard(request):
    """Admin dashboard listing uploaded PDF books, stats, and management actions."""
    query = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', 'all').strip()
    category_slug = request.GET.get('category', '').strip()

    books_qs = Book.objects.select_related('category', 'uploaded_by')

    if query:
        books_qs = books_qs.filter(
            Q(title__icontains=query)
            | Q(author__icontains=query)
            | Q(category__name__icontains=query)
        )

    if status_filter == 'published':
        books_qs = books_qs.filter(is_published=True)
    elif status_filter == 'draft':
        books_qs = books_qs.filter(is_published=False)
    else:
        status_filter = 'all'

    if category_slug:
        books_qs = books_qs.filter(category__slug=category_slug)

    paginator = Paginator(books_qs, 15)
    page_obj = paginator.get_page(request.GET.get('page'))

    aggregates = Book.objects.aggregate(
        total_books=Count('id'),
        published_books=Count('id', filter=Q(is_published=True)),
        draft_books=Count('id', filter=Q(is_published=False)),
        total_downloads=Sum('download_count'),
        total_bytes=Sum('file_size_bytes'),
    )

    stats = {
        'total_books': aggregates['total_books'] or 0,
        'published_books': aggregates['published_books'] or 0,
        'draft_books': aggregates['draft_books'] or 0,
        'total_downloads': aggregates['total_downloads'] or 0,
        'total_storage': _format_bytes(aggregates['total_bytes'] or 0),
    }

    today = timezone.localdate()
    last_30_days_start = today - timedelta(days=29)
    page_view_aggregates = DailyPageView.objects.filter(
        view_date__gte=last_30_days_start,
    ).aggregate(
        today_page_views=Sum('view_count', filter=Q(view_date=today)),
        last_30_days_page_views=Sum('view_count'),
    )
    stats.update({
        'today_page_views': page_view_aggregates['today_page_views'] or 0,
        'last_30_days_page_views': page_view_aggregates['last_30_days_page_views'] or 0,
    })
    top_viewed_books = (
        DailyPageView.objects.filter(
            view_date__gte=last_30_days_start,
            book__isnull=False,
        )
        .values('book__title', 'book__slug')
        .annotate(view_count=Sum('view_count'))
        .order_by('-view_count', 'book__title')[:5]
    )

    return render(
        request,
        'portal/dashboard.html',
        {
            'page_obj': page_obj,
            'books': page_obj.object_list,
            'stats': stats,
            'top_viewed_books': top_viewed_books,
            'categories': Category.objects.order_by('name'),
            'query': query,
            'status_filter': status_filter,
            'category_slug': category_slug,
        },
    )


@staff_required
def book_upload(request):
    """Upload a new PDF book and metadata."""
    if request.method == 'POST':
        form = BookUploadForm(request.POST, request.FILES)
        if form.is_valid():
            book = form.save(commit=False)
            book.uploaded_by = request.user
            book.save()
            messages.success(
                request,
                _('Book "%(title)s" has been uploaded successfully.') % {'title': book.title},
            )
            return redirect('portal:dashboard')
    else:
        form = BookUploadForm()

    return render(
        request,
        'portal/book_form.html',
        {
            'form': form,
            'is_edit': False,
            'page_title': _('Upload PDF Book'),
        },
    )


@staff_required
def book_edit(request, pk):
    """Edit metadata or replace files for an existing PDF book."""
    book = get_object_or_404(Book, pk=pk)
    old_pdf_name = book.pdf_file.name if book.pdf_file else ''
    old_cover_name = book.cover_image.name if book.cover_image else ''

    if request.method == 'POST':
        form = BookUploadForm(request.POST, request.FILES, instance=book)
        if form.is_valid():
            updated_book = form.save()
            new_pdf_name = updated_book.pdf_file.name if updated_book.pdf_file else ''
            new_cover_name = updated_book.cover_image.name if updated_book.cover_image else ''

            storage = updated_book.pdf_file.storage
            if old_pdf_name and old_pdf_name != new_pdf_name and storage.exists(old_pdf_name):
                storage.delete(old_pdf_name)
            if old_cover_name and old_cover_name != new_cover_name and storage.exists(old_cover_name):
                storage.delete(old_cover_name)

            messages.success(
                request,
                _('Book "%(title)s" has been updated.') % {'title': updated_book.title},
            )
            return redirect('portal:dashboard')
    else:
        form = BookUploadForm(instance=book)

    return render(
        request,
        'portal/book_form.html',
        {
            'form': form,
            'book': book,
            'is_edit': True,
            'page_title': _('Edit "%(title)s"') % {'title': book.title},
        },
    )


@staff_required
@require_POST
def book_toggle_publish(request, pk):
    """Toggle a book between published and draft status."""
    book = get_object_or_404(Book, pk=pk)
    book.is_published = not book.is_published
    book.save(update_fields=['is_published', 'updated_at'])
    state_label = _('published') if book.is_published else _('moved to drafts')
    messages.success(
        request,
        _('Book "%(title)s" was %(state)s.') % {'title': book.title, 'state': state_label},
    )
    return redirect('portal:dashboard')


@staff_required
@require_POST
def book_delete(request, pk):
    """Delete a book and its stored PDF/cover files."""
    book = get_object_or_404(Book, pk=pk)
    title = book.title
    book.delete()
    messages.success(
        request,
        _('Book "%(title)s" and its files were deleted.') % {'title': title},
    )
    return redirect('portal:dashboard')


@staff_required
def category_manage(request):
    """List and create book categories."""
    if request.method == 'POST':
        form = CategoryForm(request.POST)
        if form.is_valid():
            category = form.save()
            messages.success(
                request,
                _('Category "%(name)s" created.') % {'name': category.name},
            )
            return redirect('portal:categories')
    else:
        form = CategoryForm()

    categories = Category.objects.annotate(book_count=Count('books')).order_by('name')
    return render(
        request,
        'portal/categories.html',
        {
            'form': form,
            'categories': categories,
        },
    )


@staff_required
@require_POST
def category_delete(request, pk):
    """Delete a category; books in it become uncategorized."""
    category = get_object_or_404(Category, pk=pk)
    name = category.name
    category.delete()
    messages.success(
        request,
        _('Category "%(name)s" deleted.') % {'name': name},
    )
    return redirect('portal:categories')

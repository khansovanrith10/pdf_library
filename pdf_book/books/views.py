"""Public views for browsing, previewing, and downloading PDF books."""

from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from .models import Book, Category, DailyPageView


def _record_page_view(request, *, page_key, book=None):
    """Increment a daily aggregate without recording visitor identity."""
    if request.method != 'GET' or request.user.is_staff:
        return

    page_view, created = DailyPageView.objects.get_or_create(
        view_date=timezone.localdate(),
        page_key=page_key,
        defaults={'book': book, 'view_count': 1},
    )
    if not created:
        DailyPageView.objects.filter(pk=page_view.pk).update(
            view_count=F('view_count') + 1,
        )


def _get_accessible_book(request, slug):
    """Return a published book, or allow staff users to inspect drafts."""
    qs = Book.objects.select_related('category')
    if request.user.is_authenticated and request.user.is_staff:
        return get_object_or_404(qs, slug=slug)
    return get_object_or_404(qs, slug=slug, is_published=True)


def _serve_pdf_file(book, *, as_attachment):
    """Stream the book's PDF file as either an attachment download or inline preview."""
    if not book.pdf_file:
        raise Http404('No PDF file is attached to this book.')
    try:
        file_handle = book.pdf_file.open('rb')
    except FileNotFoundError as exc:
        raise Http404('The requested PDF file could not be found on storage.') from exc

    return FileResponse(
        file_handle,
        as_attachment=as_attachment,
        filename=book.pdf_filename,
        content_type='application/pdf',
    )


def home(request):
    """Public PDF book catalog with search, category filtering, and sorting."""
    query = request.GET.get('q', '').strip()
    category_slug = request.GET.get('category', '').strip()
    sort_key = request.GET.get('sort', 'newest').strip()

    books_qs = Book.objects.filter(is_published=True).select_related('category')

    if query:
        books_qs = books_qs.filter(
            Q(title__icontains=query)
            | Q(author__icontains=query)
            | Q(description__icontains=query)
            | Q(category__name__icontains=query)
        )

    active_category = None
    if category_slug:
        active_category = get_object_or_404(Category, slug=category_slug)
        books_qs = books_qs.filter(category=active_category)

    sort_map = {
        'newest': '-created_at',
        'popular': '-download_count',
        'title': 'title',
    }
    if sort_key not in sort_map:
        sort_key = 'newest'
    books_qs = books_qs.order_by(sort_map[sort_key], '-created_at')

    paginator = Paginator(books_qs, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    categories = (
        Category.objects.annotate(
            book_count=Count('books', filter=Q(books__is_published=True))
        )
        .filter(book_count__gt=0)
        .order_by('name')
    )
    total_published = Book.objects.filter(is_published=True).count()

    response = render(
        request,
        'books/home.html',
        {
            'page_obj': page_obj,
            'books': page_obj.object_list,
            'categories': categories,
            'active_category': active_category,
            'query': query,
            'sort_key': sort_key,
            'total_published': total_published,
        },
    )
    _record_page_view(request, page_key='home')
    return response


def favorites(request):
    """Show published books selected in this browser's local favorites list."""
    requested_ids = []
    seen_ids = set()
    for value in request.GET.get('ids', '').split(','):
        if value.isascii() and value.isdecimal() and len(value) <= 20:
            book_id = int(value)
            if book_id not in seen_ids:
                requested_ids.append(book_id)
                seen_ids.add(book_id)

    books_by_id = {}
    for offset in range(0, len(requested_ids), 500):
        books = Book.objects.filter(
            pk__in=requested_ids[offset:offset + 500],
            is_published=True,
        ).select_related('category')
        books_by_id.update((book.pk, book) for book in books)

    ordered_books = [books_by_id[book_id] for book_id in requested_ids if book_id in books_by_id]
    return render(request, 'books/favorites.html', {'books': ordered_books})


def book_detail(request, slug):
    """Display full book metadata, inline PDF preview, and download action."""
    book = _get_accessible_book(request, slug)
    related_books = []
    if book.category_id:
        related_books = list(
            Book.objects.filter(is_published=True, category_id=book.category_id)
            .exclude(pk=book.pk)
            .select_related('category')[:4]
        )

    response = render(
        request,
        'books/book_detail.html',
        {
            'book': book,
            'related_books': related_books,
        },
    )
    _record_page_view(request, page_key=f'book:{book.pk}', book=book)
    return response


def book_download(request, slug):
    """Record a download and serve the PDF as a downloadable attachment."""
    book = _get_accessible_book(request, slug)
    Book.objects.filter(pk=book.pk).update(download_count=F('download_count') + 1)
    return _serve_pdf_file(book, as_attachment=True)


def book_preview(request, slug):
    """Serve the PDF inline for in-browser reading inside the preview frame."""
    book = _get_accessible_book(request, slug)
    return _serve_pdf_file(book, as_attachment=False)

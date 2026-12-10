from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .forms import CommentForm, PostForm, ProfileForm
from .models import Category, Comment, Post

POSTS_PER_PAGE = 10
POST_TEMPLATE = 'blog/create.html'
COMMENT_TEMPLATE = 'blog/comment.html'


def public_filter():
    return Q(
        is_published=True,
        category__is_published=True,
        pub_date__lte=timezone.now(),
    )


def posts_for_list(queryset):
    return queryset.select_related('author', 'category', 'location').annotate(
        comment_count=Count('comments'),
    ).order_by('-pub_date', '-pk')


def paginate(request, queryset):
    return Paginator(posts_for_list(queryset), POSTS_PER_PAGE).get_page(
        request.GET.get('page'),
    )


def visible_post(request, post_id):
    visibility = public_filter()
    if request.user.is_authenticated:
        visibility |= Q(author=request.user)
    return get_object_or_404(
        Post.objects.select_related('author', 'category', 'location')
        .filter(visibility),
        pk=post_id,
    )


def render_detail(request, post, form=None):
    if form is None:
        form = CommentForm()
    return render(request, 'blog/detail.html', {
        'post': post,
        'form': form,
        'comments': post.comments.select_related('author'),
    })


def index(request):
    return render(request, 'blog/index.html', {
        'page_obj': paginate(request, Post.objects.filter(public_filter())),
    })


def post_detail(request, post_id):
    return render_detail(request, visible_post(request, post_id))


def category_posts(request, category_slug):
    category = get_object_or_404(
        Category, slug=category_slug, is_published=True,
    )
    posts = category.posts.filter(public_filter())
    return render(request, 'blog/category.html', {
        'category': category,
        'page_obj': paginate(request, posts),
    })


def profile(request, username):
    user = get_object_or_404(get_user_model(), username=username)
    posts = user.posts.all()
    if request.user != user:
        posts = posts.filter(public_filter())
    return render(request, 'blog/profile.html', {
        'profile': user,
        'page_obj': paginate(request, posts),
    })


@login_required
def edit_profile(request):
    form = ProfileForm(
        request.POST if request.method == 'POST' else None,
        instance=request.user,
    )
    if form.is_valid():
        user = form.save()
        return redirect('blog:profile', username=user.username)
    return render(request, 'blog/user.html', {'form': form})


def bound_post_form(request, instance=None):
    if request.method == 'POST':
        return PostForm(request.POST, request.FILES, instance=instance)
    return PostForm(instance=instance)


@login_required
def create_post(request):
    form = bound_post_form(request)
    if form.is_valid():
        post = form.save(commit=False)
        post.author = request.user
        post.save()
        return redirect('blog:profile', username=request.user.username)
    return render(request, POST_TEMPLATE, {'form': form})


@login_required
def edit_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if request.user.pk != post.author_id:
        return redirect('blog:post_detail', post_id=post_id)
    form = bound_post_form(request, instance=post)
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, POST_TEMPLATE, {'form': form})


@login_required
def delete_post(request, post_id):
    post = get_object_or_404(Post, pk=post_id)
    if request.user.pk != post.author_id:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        post.delete()
        return redirect('blog:profile', username=request.user.username)
    return render(request, POST_TEMPLATE, {'form': PostForm(instance=post)})


@login_required
@require_POST
def add_comment(request, post_id):
    post = visible_post(request, post_id)
    form = CommentForm(request.POST)
    if not form.is_valid():
        return render_detail(request, post, form)
    comment = form.save(commit=False)
    comment.author = request.user
    comment.post = post
    comment.save()
    return redirect('blog:post_detail', post_id=post_id)


def get_comment(request, post_id, comment_id):
    post = visible_post(request, post_id)
    return get_object_or_404(
        Comment.objects.select_related('author'), post=post, pk=comment_id,
    )


@login_required
def edit_comment(request, post_id, comment_id):
    comment = get_comment(request, post_id, comment_id)
    if request.user.pk != comment.author_id:
        return redirect('blog:post_detail', post_id=post_id)
    form = CommentForm(
        request.POST if request.method == 'POST' else None,
        instance=comment,
    )
    if form.is_valid():
        form.save()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, COMMENT_TEMPLATE, {
        'form': form, 'comment': comment,
    })


@login_required
def delete_comment(request, post_id, comment_id):
    comment = get_comment(request, post_id, comment_id)
    if request.user.pk != comment.author_id:
        return redirect('blog:post_detail', post_id=post_id)
    if request.method == 'POST':
        comment.delete()
        return redirect('blog:post_detail', post_id=post_id)
    return render(request, COMMENT_TEMPLATE, {'comment': comment})

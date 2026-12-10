from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Category, Comment, Post


class PublicVisibilityTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.owner = user_model.objects.create_user(username='edit')
        self.reader = user_model.objects.create_user(username='reader')
        self.category = Category.objects.create(
            title='Путешествия', slug='trips',
            description='Тестовая категория',
        )

    def make_post(self, title, days=-1):
        return Post.objects.create(
            title=title,
            text='Тестовый текст',
            author=self.owner,
            category=self.category,
            pub_date=timezone.now() + timedelta(days=days),
        )

    def test_owner_can_view_after_category_is_deleted(self):
        post = self.make_post('Запись без категории')
        self.category.delete()
        detail = reverse('blog:post_detail', args=(post.pk,))
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(detail), 'Без категории')
        profile = reverse('blog:profile', args=(self.owner.username,))
        self.assertContains(self.client.get(profile), post.title)

    def test_concealed_posts_remain_private(self):
        delayed = self.make_post('Будущая запись', days=1)
        detail = reverse('blog:post_detail', args=(delayed.pk,))
        self.client.force_login(self.reader)
        self.assertEqual(self.client.get(detail).status_code, 404)
        comment = reverse('blog:add_comment', args=(delayed.pk,))
        self.assertEqual(self.client.post(comment, {'text': 'Тест'})
                         .status_code, 404)
        self.assertFalse(Comment.objects.exists())
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(detail), delayed.title)

    def test_comment_url_cannot_point_to_a_different_post(self):
        first = self.make_post('Первая запись')
        second = self.make_post('Вторая запись')
        comment = Comment.objects.create(
            author=self.reader, post=first, text='Комментарий',
        )
        self.client.force_login(self.reader)
        bad_url = reverse('blog:delete_comment', args=(second.pk, comment.pk))
        self.assertEqual(self.client.post(bad_url).status_code, 404)
        self.assertTrue(Comment.objects.filter(pk=comment.pk).exists())


class LocalEmailTests(TestCase):
    def test_password_reset_writes_local_email(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from django.test import override_settings

        address = 'local-reset@example.test'
        get_user_model().objects.create_user(
            username='local-reset', email=address, password='sample-only-18',
        )
        with TemporaryDirectory() as output, override_settings(
            EMAIL_BACKEND='django.core.mail.backends.filebased.EmailBackend',
            EMAIL_FILE_PATH=output,
        ):
            response = self.client.post(
                reverse('password_reset'), {'email': address},
            )
            self.assertRedirects(response, reverse('password_reset_done'))
            files = list(Path(output).iterdir())
            self.assertEqual(len(files), 1)
            message = files[0].read_text()
            self.assertIn(address, message)
            self.assertIn('/auth/reset/', message)

import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Layout, PageHeader, EmptyState } from '../components/Layout';
import { Card, CardContent, LoadingSpinner, Badge } from '../components/ui';
import api from '../services/api';
import { SharedWishlist } from '../types';

export function SharedWishlistsPage() {
  const [wishlists, setWishlists] = useState<SharedWishlist[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchSharedWishlists = async () => {
      try {
        const data = await api.getSharedWishlists();
        setWishlists(data);
      } catch (error) {
        console.error('Failed to fetch shared wishlists:', error);
      } finally {
        setLoading(false);
      }
    };

    fetchSharedWishlists();
  }, []);

  if (loading) {
    return (
      <Layout>
        <div className="flex items-center justify-center h-64">
          <LoadingSpinner size="lg" />
        </div>
      </Layout>
    );
  }

  return (
    <Layout>
      <PageHeader
        title="Shared With Me"
        subtitle="Wishlists others have shared with you"
      />

      {wishlists.length === 0 ? (
        <Card>
          <CardContent className="py-12">
            <EmptyState
              icon="👥"
              title="No shared wishlists"
              description="When someone shares their wishlist with you, it will appear here. You'll be able to view their items and mark them as purchased!"
            />
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {wishlists.map((wishlist) => (
            <Link key={wishlist.id} to={`/wishlists/${wishlist.id}`}>
              <Card className="h-full hover:shadow-lg transition-shadow cursor-pointer">
                <CardContent className="p-6">
                  <div className="flex items-start justify-between mb-4">
                    <div className="text-4xl">{wishlist.icon || '🎁'}</div>
                    {wishlist.permission_level === 'manager'
                      ? <Badge variant="info">⚙ Manager</Badge>
                      : wishlist.permission_level === 'editor'
                        ? <Badge variant="success">✏ Editor</Badge>
                        : <Badge variant="default">👁 Viewer</Badge>}
                  </div>
                  <h3 className="text-xl font-semibold text-gray-900 dark:text-gray-100 dark:text-gray-100 mb-2">
                    {wishlist.name}
                  </h3>
                  <p className="text-gray-600 dark:text-gray-400 text-sm mb-2">
                    Shared by <span className="font-medium">{wishlist.owner}</span>
                  </p>
                  {wishlist.description && (
                    <p className="text-gray-500 dark:text-gray-400 text-sm mb-4 line-clamp-2">
                      {wishlist.description}
                    </p>
                  )}
                  <div className="flex items-center justify-between text-sm">
                    <span className="text-gray-500">
                      Shared {new Date(wishlist.shared_at).toLocaleDateString()}
                    </span>
                    <span className="text-goblin-600 dark:text-goblin-400 font-medium">View →</span>
                  </div>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </Layout>
  );
}

import React, { useState } from 'react';
import { View, Text, TouchableOpacity } from 'react-native';
import { useRouter } from 'expo-router';
import { Icon } from '@/shared/ui/Icon';
import { HeaderSearchModal } from '@/shared/components/HeaderSearchModal';
import { useNotifications } from '@/features/profile/hooks/useNotifications';

interface HeaderActionsProps {
  unreadNotificationsCount?: number;
  iconColor?: string;
  onPressNotifications?: () => void;
  onPressSearch?: () => void;
  showBell?: boolean;
}

export const HeaderActions: React.FC<HeaderActionsProps> = ({
  unreadNotificationsCount,
  iconColor = '#FFFFFF',
  onPressNotifications,
  onPressSearch,
  showBell = true,
}) => {
  const router = useRouter();
  const [searchModalVisible, setSearchModalVisible] = useState(false);
  const { unreadCount: liveUnreadCount } = useNotifications();

  const finalUnreadCount =
    unreadNotificationsCount !== undefined ? unreadNotificationsCount : liveUnreadCount;
  const hasUnread = finalUnreadCount > 0;

  const handleNotificationsPress = () => {
    if (onPressNotifications) {
      onPressNotifications();
    } else {
      router.push('/(app)/notifications');
    }
  };

  const handleSearchPress = () => {
    if (onPressSearch) {
      onPressSearch();
    } else {
      setSearchModalVisible(true);
    }
  };

  return (
    <View className="flex-row items-center gap-2">
      {showBell && (
        <TouchableOpacity
          activeOpacity={0.7}
          onPress={handleNotificationsPress}
          className="wx-9 hx-9 items-center justify-center relative"
        >
          <Icon
            name={hasUnread ? 'solar:bell-bold' : 'f7:bell'}
            size={24}
            color={iconColor}
          />
          {hasUnread && (
            <View className="absolute top-0.5 right-0.5 min-w-[16px] hx-4 rounded-full bg-red-500 items-center justify-center px-1">
              <Text className="font-montserrat-bold text-[9px] text-white font-bold">
                {finalUnreadCount > 99 ? '99+' : finalUnreadCount}
              </Text>
            </View>
          )}
        </TouchableOpacity>
      )}

      <TouchableOpacity
        activeOpacity={0.7}
        onPress={handleSearchPress}
        className="wx-9 hx-9 items-center justify-center relative"
      >
        <Icon name="bitcoin-icons:search-filled" size={24} color={iconColor} />
      </TouchableOpacity>

      <HeaderSearchModal
        visible={searchModalVisible}
        onClose={() => setSearchModalVisible(false)}
      />
    </View>
  );
};

export default HeaderActions;
